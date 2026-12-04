import logging


def test_request_id_header_present(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert "X-Request-ID" in response.headers


def test_request_id_is_in_request_logs(client, caplog):
    with caplog.at_level(logging.INFO):
        response = client.get("/api/v1/health")

    request_id = response.headers["X-Request-ID"]
    assert any(request_id in record.getMessage() for record in caplog.records)


def test_request_ids_are_unique(client):
    r1 = client.get("/api/v1/health")
    r2 = client.get("/api/v1/health")

    assert (
        r1.headers["X-Request-ID"]
        != r2.headers["X-Request-ID"]
    )