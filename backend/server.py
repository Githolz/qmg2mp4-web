from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse, FileResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
import subprocess
import uuid
import sys
import os

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- FRONTEND ----------------
HTML = """
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>QMG Converter</title>
<style>
body { background:#0f1115; color:white; font-family:Arial; text-align:center; padding:40px; }
.card { background:#1a1d24; padding:20px; border-radius:12px; width:420px; margin:auto; }
button { padding:10px; margin-top:10px; cursor:pointer; }
video { width:100%; margin-top:20px; display:none; }
</style>
</head>
<body>

<div class="card">
<h2>QMG Converter</h2>

<input type="file" id="file" accept=".qmg"><br>
<button onclick="upload()">Convert</button>

<p id="status"></p>

<video id="vid" controls></video>
</div>

<script>
async function upload() {
    const file = document.getElementById("file").files[0];
    const status = document.getElementById("status");
    const vid = document.getElementById("vid");

    if (!file) {
        alert("Select a file");
        return;
    }

    let form = new FormData();
    form.append("file", file);

    status.innerText = "Converting...";

    const res = await fetch("/convert", {
        method: "POST",
        body: form
    });

    if (!res.ok) {
        const err = await res.text();
        status.innerText = "ERROR: " + err;
        return;
    }

    const blob = await res.blob();
    const url = URL.createObjectURL(blob);

    vid.src = url;
    vid.style.display = "block";
    vid.play();

    status.innerText = "Done!";
}
</script>

</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
def home():
    return HTML


# ---------------- CONVERT ----------------
@app.post("/convert")
async def convert(file: UploadFile = File(...)):
    try:
        file_id = str(uuid.uuid4())

        input_path = f"{file_id}.qmg"
        output_path = f"{file_id}.mp4"

        # save input file
        with open(input_path, "wb") as f:
            f.write(await file.read())

        # run converter
        result = subprocess.run([
            sys.executable,
            "qmgToMp4.py",
            input_path,
            output_path
        ], capture_output=True, text=True)

        # DEBUG OUTPUT (important)
        print("STDOUT:", result.stdout)
        print("STDERR:", result.stderr)

        if result.returncode != 0:
            return PlainTextResponse(result.stderr, status_code=500)

        # ensure file exists
        if not os.path.exists(output_path):
            return PlainTextResponse("MP4 not created", status_code=500)

        # ensure file is not empty
        if os.path.getsize(output_path) == 0:
            return PlainTextResponse("MP4 is empty", status_code=500)

        return FileResponse(
            path=output_path,
            media_type="video/mp4",
            filename="output.mp4"
        )

    except Exception as e:
        import traceback
        return PlainTextResponse(traceback.format_exc(), status_code=500)