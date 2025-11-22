import io
import os
from flask import Flask, request, jsonify, send_file, send_from_directory
import subprocess
import threading
import uuid
from pathlib import Path
import zipfile
import tempfile
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

FRONTEND_ORIGIN = os.getenv('FRONTEND_ORIGIN')

CORS(app)

CORS(app, origins=[
  # "http://localhost:3000",
  # "http://localhost:5500",
  # "http://127.0.0.1:5500",
  FRONTEND_ORIGIN,
])

MUSIC_DIR = "/root/Music"
PODCAST_DIR = "/root/Music/Zotify Podcasts"

# Track download jobs
jobs = {}

def download_task(job_id, url):
    jobs[job_id]['status'] = 'downloading'

    print('➡️ download_task')
    print(url)
    print('➡️ FRONTEND_ORIGIN')
    print(FRONTEND_ORIGIN)

    # Get files before download
    before = set(Path(MUSIC_DIR).rglob('*.*')) | set(Path(PODCAST_DIR).rglob('*.*'))
    
    result = subprocess.run(
        ["python3", "-m", "zotify", url],
        capture_output=True,
        text=True
    )
    
    # Get files after download
    after = set(Path(MUSIC_DIR).rglob('*.*')) | set(Path(PODCAST_DIR).rglob('*.*'))
    new_files = list(after - before)
    
    if result.returncode == 0:
        jobs[job_id]['status'] = 'completed'
        jobs[job_id]['files'] = [str(f) for f in new_files]
        # print(result)
    else:
        jobs[job_id]['status'] = 'failed'
        jobs[job_id]['error'] = result.stderr

@app.route('/hello', methods=['GET'])
def hello():
    return jsonify({"hello": "myguyyyyy", "status": "success"}), 202

@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico', mimetype='image/vnd.microsoft.icon')

@app.route('/download', methods=['POST'])
def download():
    paramUrl = request.json.get('url')
    # strip away search params
    url = paramUrl.split('?')[0]
    if not url:
        return jsonify({"error": "URL required"}), 400
    
    print('➡️ request URL')
    print(url)
    
    job_id = str(uuid.uuid4())
    jobs[job_id] = {'status': 'pending', 'url': url, 'files': []}
    
    thread = threading.Thread(target=download_task, args=(job_id, url), daemon=True)
    thread.start()
    
    return jsonify({"job_id": job_id, "status": "started"}), 202

@app.route('/status/<job_id>', methods=['GET'])
def status(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)

@app.route('/files/<job_id>', methods=['GET'])
def get_files(job_id):
    job = jobs.get(job_id)
    if not job or job['status'] != 'completed':
        return jsonify({"error": "Job not ready"}), 404

    files = [Path(f) for f in job['files']]
    # TODO find out if these files are empty? how to 
    print("➡️ get_files")
    print(files)

    if len(files) == 0:
      return jsonify({"error": "Job downloaded Zero files"}), 505
    
    # Single file - send directly
    if len(files) == 1:
        return send_file(files[0], as_attachment=True)
    
    # Multiple files - create zip in memory
    memory_file = io.BytesIO()
    
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for file in files:
            # Verify file exists before adding
            if file.exists():
                zipf.write(file, arcname=file.name)
            else:
                print(f"WARNING: File not found: {file}")
    
    # Seek to beginning of the BytesIO buffer
    memory_file.seek(0)
    
    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'{job_id}.zip'
    )

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)