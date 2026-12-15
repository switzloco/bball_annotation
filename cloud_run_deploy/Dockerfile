FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY index.html server.py pickup_hub.py sports_triage_scorer.py pickup_hub_ui.js d1_graph_lab_ui.js majestic_hygiene.py play_by_play.md youtube_description.txt og_preview.jpg training_feedback.json training_corrections.jsonl majestic_games_bundle.json crew_master_roster.json campbell_united_colab_pipeline.ipynb /app/
COPY data/ /app/data/

ENV PORT=8080
EXPOSE 8080

CMD ["python", "server.py"]
