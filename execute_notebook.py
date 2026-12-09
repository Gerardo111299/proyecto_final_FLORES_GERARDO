import os
import time
import nbformat
from jupyter_client import KernelManager

proj_dir = r"C:\Users\ASUS\.gemini\antigravity\scratch\proyecto_simulacion_mod600"
nb_path = os.path.join(proj_dir, "proyecto_flores_luis.ipynb")

with open(nb_path, "r", encoding="utf-8") as f:
    nb = nbformat.read(f, as_version=4)

km = KernelManager()
km.start_kernel(cwd=proj_dir)
kc = km.client()
kc.start_channels()
kc.wait_for_ready(timeout=60)

exec_count = 0
t_start = time.time()

try:
    for idx, cell in enumerate(nb.cells):
        if cell.cell_type != "code":
            continue
        exec_count += 1
        cell.execution_count = exec_count
        cell.outputs = []

        t0 = time.time()
        msg_id = kc.execute(cell.source)

        while True:
            msg = kc.get_iopub_msg(timeout=600)
            if msg.get("parent_header", {}).get("msg_id") != msg_id:
                continue
            mtype = msg["msg_type"]
            content = msg["content"]

            if mtype == "stream":
                cell.outputs.append(nbformat.v4.new_output(
                    output_type="stream",
                    name=content["name"],
                    text=content["text"]
                ))
            elif mtype == "display_data":
                cell.outputs.append(nbformat.v4.new_output(
                    output_type="display_data",
                    data=content["data"],
                    metadata=content.get("metadata", {})
                ))
            elif mtype == "execute_result":
                cell.outputs.append(nbformat.v4.new_output(
                    output_type="execute_result",
                    execution_count=content["execution_count"],
                    data=content["data"],
                    metadata=content.get("metadata", {})
                ))
            elif mtype == "error":
                cell.outputs.append(nbformat.v4.new_output(
                    output_type="error",
                    ename=content["ename"],
                    evalue=content["evalue"],
                    traceback=content["traceback"]
                ))
                raise RuntimeError(f"Error in cell {idx}: {content['ename']}: {content['evalue']}")
            elif mtype == "status" and content.get("execution_state") == "idle":
                break

        print(f"Cell {idx} (exec {exec_count}) finished in {time.time() - t0:.2f}s", flush=True)
finally:
    kc.stop_channels()
    km.shutdown_kernel(now=True)

with open(nb_path, "w", encoding="utf-8") as f:
    nbformat.write(nb, f)

print(f"All cells executed cleanly in {time.time() - t_start:.2f}s -> {nb_path}")
