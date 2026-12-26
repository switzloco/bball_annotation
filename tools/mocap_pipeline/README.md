# Campbell United Film Room → Unity 6 3D Mocap Pipeline

Open [campbell_film_to_unity_mocap.ipynb](./campbell_film_to_unity_mocap.ipynb) in Google Colab (GPU runtime recommended — works right from your phone!).

1. Paste a GCS highlight `.mp4` URL, YouTube URL + timestamp window, or upload a clip.
2. Runs YOLOv8 person tracking + MediaPipe Heavy 33-joint 3D pose extraction.
3. Auto-detects **left-handed vs right-handed release apex** (e.g., Park Josh `#15` lefty 3PT jumper).
4. Exports `.bvh` and `CampbellAnimClip.json` ready to drop into `campbell-united-unity/Assets/_Project/Animations/`.
