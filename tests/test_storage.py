from k2kali import storage


def test_connect_uses_airflow_database_host_override(monkeypatch):
    observed = {}

    def fake_connect(**kwargs):
        observed.update(kwargs)

    monkeypatch.setenv("K2KALI_DB_HOST", "host.docker.internal")
    monkeypatch.setattr(storage.psycopg2, "connect", fake_connect)

    storage.connect(
        {
            "K2KALI_DB_PORT": "5433",
            "POSTGRES_DB": "k2kali",
            "POSTGRES_USER": "k2kali",
            "POSTGRES_PASSWORD": "test-secret",
        }
    )

    assert observed["host"] == "host.docker.internal"
    assert observed["port"] == 5433


def test_connect_defaults_to_localhost_when_no_host_override(monkeypatch):
    observed = {}

    def fake_connect(**kwargs):
        observed.update(kwargs)

    monkeypatch.delenv("K2KALI_DB_HOST", raising=False)
    monkeypatch.setattr(storage.psycopg2, "connect", fake_connect)

    storage.connect(
        {
            "K2KALI_DB_PORT": "5433",
            "POSTGRES_DB": "k2kali",
            "POSTGRES_USER": "k2kali",
            "POSTGRES_PASSWORD": "test-secret",
        }
    )

    assert observed["host"] == "127.0.0.1"
