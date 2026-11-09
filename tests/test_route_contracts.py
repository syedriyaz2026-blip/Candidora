from fastapi.routing import APIRoute

from backend.api import agency, agency_portal, operations, public
from backend.main import app


def _http_routes(module):
    return [route for route in module.router.routes if isinstance(route, APIRoute)]


def test_public_job_contract_has_one_canonical_owner():
    public_paths = {route.path for route in _http_routes(public)}
    agency_paths = {route.path for route in _http_routes(agency)}

    assert public_paths == {"/api/public/jobs", "/api/public/jobs/{job_ref}"}
    assert not public_paths.intersection(agency_paths)
    assert {"/api/agency/public/jobs", "/api/agency/public/jobs/{job_id}"}.issubset(agency_paths)


def test_agency_dashboard_contract_has_one_canonical_owner():
    portal_paths = {route.path for route in _http_routes(agency_portal)}
    operations_paths = {route.path for route in _http_routes(operations)}

    assert "/api/agency/dashboard" in portal_paths
    assert "/api/agency/dashboard" not in operations_paths
    assert "/api/agency/dashboard/legacy" in operations_paths


def test_openapi_operation_ids_are_unique():
    schema = app.openapi()
    operation_ids = [
        operation["operationId"]
        for path in schema["paths"].values()
        for operation in path.values()
        if isinstance(operation, dict) and "operationId" in operation
    ]

    assert len(operation_ids) == len(set(operation_ids))
