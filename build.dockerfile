FROM python:3.11-slim-bookworm
WORKDIR /data/Resume-Matcher
RUN apt-get update
RUN apt-get install -y build-essential git
RUN pip install -U pip setuptools wheel
COPY requirements.txt requirements.txt
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8501
RUN python download_model.py
RUN python run_first.py
ENTRYPOINT [ "streamlit", "run", "streamlit_app.py"]