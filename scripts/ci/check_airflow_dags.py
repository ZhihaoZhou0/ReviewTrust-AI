"""Validate the deployed Airflow DAGs without starting a scheduler."""

from airflow.dag_processing.dagbag import DagBag


def main():
    bag = DagBag(dag_folder="/opt/airflow/dags")
    assert not bag.import_errors, bag.import_errors

    etl = bag.dags["reviewtrust_etl"]
    assert etl.max_active_runs == 1 and not etl.catchup
    assert {task.task_id: set(task.upstream_task_ids) for task in etl.tasks} == {
        "extract_check": set(),
        "clean": {"extract_check"},
        "validate": {"clean"},
        "incremental_load": {"validate"},
        "monitor": {"incremental_load"},
        "mcauley_prepare": set(),
        "mcauley_load": {"monitor", "mcauley_prepare"},
        "mcauley_verify": {"mcauley_load"},
        "mcauley_refresh": {"mcauley_verify"},
    }
    assert all(
        task.retries == 2 and task.retry_delay.total_seconds() == 60
        for task in etl.tasks
    )

    retry = bag.dags["reviewtrust_retry_test"]
    failure = retry.get_task("simulate_temporary_failure")
    assert failure.retries == 1 and failure.retry_delay.total_seconds() == 15
    assert set(retry.get_task("confirm_recovery").upstream_task_ids) == {
        failure.task_id
    }
    print("Airflow DAG imports, upstream dependencies and retry settings passed.")


if __name__ == "__main__":
    main()
