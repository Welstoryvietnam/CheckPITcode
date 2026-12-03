"""
test_v3_system.py — Kiểm thử tự động cho Hệ thống Quản lý & Tra cứu MST TNCN v3.0.
"""

import os
import sys
import tempfile
import pytest
from fastapi.testclient import TestClient

# Dùng SQLite tạm riêng cho bộ test trước khi import core.database
_TMP_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TMP_DB.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB.name}"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from web_app import app  # noqa: E402
from core.database import db_session, init_db  # noqa: E402
from core.services import record_lookup_result  # noqa: E402


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_default_admin_login_and_rbac(client: TestClient):
    admin_token = _login(client, "admin", "admin123")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Tạo tài khoản Kế toán (accountant)
    r_create = client.post(
        "/api/users",
        headers=headers,
        json={"username": "ketoan1", "password": "user123", "full_name": "Kế toán 1", "role": "accountant"},
    )
    assert r_create.status_code == 200

    # Kế toán đăng nhập không được phép tạo user hoặc thêm nhân sự (403 Forbidden)
    acc_token = _login(client, "ketoan1", "user123")
    acc_headers = {"Authorization": f"Bearer {acc_token}"}

    r_forbidden_users = client.get("/api/users", headers=acc_headers)
    assert r_forbidden_users.status_code == 403

    r_forbidden_emp = client.post(
        "/api/employees",
        headers=acc_headers,
        json={"cccd": "012345678901", "full_name": "Test"},
    )
    assert r_forbidden_emp.status_code == 403


def test_employee_and_status_change_alert(client: TestClient):
    admin_token = _login(client, "admin", "admin123")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Thêm nhân sự
    r_emp = client.post(
        "/api/employees",
        headers=headers,
        json={"employee_code": "NV001", "full_name": "Nguyễn Văn A", "cccd": "030085008480", "department": "Kế toán"},
    )
    assert r_emp.status_code == 200

    # Lần tra 1: Đang hoạt động
    with db_session() as db:
        res1 = record_lookup_result(
            db,
            input_value="030085008480",
            data={"mst": "030085008480", "name": "Nguyễn Văn A", "tax_authority": "Thuế Bắc Ninh", "status": "NNT đang hoạt động"},
            checked_by="admin",
        )
        assert res1["is_status_changed"] is False

    # Lần tra 2: Thay đổi sang Ngừng hoạt động -> tự động sinh cảnh báo AlertLog
    with db_session() as db:
        res2 = record_lookup_result(
            db,
            input_value="030085008480",
            data={"mst": "030085008480", "name": "Nguyễn Văn A", "tax_authority": "Thuế Bắc Ninh", "status": "NNT ngừng hoạt động"},
            checked_by="scheduler",
        )
        assert res2["is_status_changed"] is True

    # Kiểm tra Dashboard stats & History
    r_stats = client.get("/api/dashboard/stats", headers=headers)
    assert r_stats.status_code == 200
    stats = r_stats.json()
    assert stats["total_employees"] >= 1
    assert stats["inactive_count"] >= 1
    assert stats["unread_alerts"] >= 1

    r_hist = client.get("/api/history?q=030085008480", headers=headers)
    assert r_hist.status_code == 200
    assert len(r_hist.json()) == 2
    assert r_hist.json()[0]["is_status_changed"] is True


def test_scheduler_config_endpoint(client: TestClient):
    admin_token = _login(client, "admin", "admin123")
    headers = {"Authorization": f"Bearer {admin_token}"}

    r_get = client.get("/api/scheduler", headers=headers)
    assert r_get.status_code == 200
    assert r_get.json()["interval_hours"] == 24

    r_put = client.put(
        "/api/scheduler",
        headers=headers,
        json={"enabled": False, "interval_hours": 12, "run_hour": 3},
    )
    assert r_put.status_code == 200
    assert client.get("/api/scheduler", headers=headers).json()["interval_hours"] == 12


def test_registration_05dk_htkk_and_xml(client: TestClient):
    admin_token = _login(client, "admin", "admin123")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Tra cứu không thấy -> tự động đưa vào danh sách Chờ đăng ký
    with db_session() as db:
        record_lookup_result(
            db,
            input_value="099999888777",
            data=None,
            result_status="Không tìm thấy",
            note="NOT_FOUND",
            checked_by="admin",
            sync_employee=True,
        )

    pending = client.get("/api/registration/pending", headers=headers).json()
    target = next((x for x in pending if x["cccd"] == "099999888777"), None)
    assert target is not None
    assert target["reg_status"] == "Chờ đăng ký"

    # 2. Cập nhật thông tin mẫu 05-ĐK-TH-TCT
    r_upd = client.put(
        f"/api/employees/{target['id']}/registration",
        headers=headers,
        json={
            "full_name": "Trần Văn Mới",
            "date_of_birth": "15/08/1998",
            "gender": "Nam",
            "nationality": "Việt Nam",
            "id_issue_date": "10/05/2021",
            "id_issue_place": "Cục CS QLHC về TTXH",
            "address": "Hà Nội",
        },
    )
    assert r_upd.status_code == 200

    # 3. Xuất Excel HTKK & XML 05-ĐK-TH-TCT
    r_xl = client.post("/api/registration/export-htkk", headers=headers, json={"employee_ids": [target["id"]]})
    assert r_xl.status_code == 200
    assert len(r_xl.content) > 100

    r_xml = client.post(
        "/api/registration/export-xml",
        headers=headers,
        json={
            "employee_ids": [target["id"]],
            "company_mst": "0101234567",
            "company_name": "Welstory Vietnam",
            "tax_office": "Cục Thuế Hà Nội",
        },
    )
    assert r_xml.status_code == 200
    xml_text = r_xml.content.decode("utf-8")
    assert "<maTKhai>05-DK-TH-TCT</maTKhai>" in xml_text
    assert "<soGiayTo>099999888777</soGiayTo>" in xml_text

    # 4. Đánh dấu đã nộp -> sau đó tra cứu thành công -> tự chuyển sang Đã cấp MST
    r_mark = client.post("/api/registration/mark-submitted", headers=headers, json={"employee_ids": [target["id"]]})
    assert r_mark.status_code == 200

    with db_session() as db:
        record_lookup_result(
            db,
            input_value="099999888777",
            data={"mst": "099999888777", "name": "Trần Văn Mới", "tax_authority": "Thuế Hà Nội", "status": "NNT đang hoạt động"},
            checked_by="admin",
        )

    all_emps = client.get("/api/registration/pending?include_all=true", headers=headers).json()
    updated_emp = next(x for x in all_emps if x["id"] == target["id"])
    assert updated_emp["reg_status"] == "Đã cấp MST"

