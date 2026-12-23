FROM apache/airflow:2.10.5-python3.12

COPY airflow/requirements.txt /requirements-airflow.txt
COPY requirements-dbt.txt /requirements-dbt.txt

USER airflow
RUN pip install --no-cache-dir \
    "apache-airflow==2.10.5" \
    -r /requirements-airflow.txt \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-2.10.5/constraints-3.12.txt"

USER root
RUN mkdir -p /opt/k2kali && chown airflow:root /opt/k2kali

USER airflow
RUN python -m venv /opt/k2kali/.venv \
    && /opt/k2kali/.venv/bin/pip install --no-cache-dir -r /requirements-dbt.txt
