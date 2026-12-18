FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt

RUN useradd --create-home --uid 10001 reviewer && mkdir index && chown reviewer index
COPY solution/ solution/
COPY data/ data/
COPY validation/ validation/
COPY submission/ submission/
COPY test_solution.py review.py ./

USER reviewer
CMD ["python", "review.py"]
