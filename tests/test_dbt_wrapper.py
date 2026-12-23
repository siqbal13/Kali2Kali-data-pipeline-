from scripts import dbt


def test_dbt_wrapper_prefers_project_virtual_environment(monkeypatch, tmp_path):
    executable = tmp_path / "dbt"
    executable.touch()
    monkeypatch.setattr(dbt, "DBT_EXECUTABLE", executable)
    monkeypatch.setattr(dbt.shutil, "which", lambda _: None)

    assert dbt.resolve_dbt_executable() == str(executable)


def test_dbt_wrapper_falls_back_to_container_path(monkeypatch, tmp_path):
    monkeypatch.setattr(dbt, "DBT_EXECUTABLE", tmp_path / ".venv" / "bin" / "dbt")
    monkeypatch.setattr(dbt.shutil, "which", lambda _: "/usr/local/bin/dbt")

    assert dbt.resolve_dbt_executable() == "/usr/local/bin/dbt"
