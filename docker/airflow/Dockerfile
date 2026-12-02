FROM apache/airflow:3.3.2-python3.12

# Keep Airflow pinned to the image version while installing the ETL dependencies.
COPY requirements/pipeline.txt requirements/analytics.txt /tmp/requirements/
RUN pip install --no-cache-dir \
    "apache-airflow==3.3.2" \
    -r /tmp/requirements/pipeline.txt \
    -r /tmp/requirements/analytics.txt
