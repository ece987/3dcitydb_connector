FROM python:3.13

LABEL maintainer="ece.atesoglu@tum.de"
LABEL composition=citydb-backend

RUN useradd --home-dir /home/backend --create-home --shell /bin/bash backend
RUN usermod --append --groups root backend

WORKDIR /home/backend

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --upgrade pip

COPY app/ /home/backend/app/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
