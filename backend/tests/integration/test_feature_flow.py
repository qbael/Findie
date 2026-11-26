from hashlib import sha256
from pathlib import Path
import os
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from sqlalchemy import text

from scripts.reindex import rebuild

from backend.app.features.authentication.service import AuthenticationService
from backend.app.main import create_app
from backend.app.infrastructure.maintenance.run import Maintenance
from backend.app.shared.dependencies import COOKIE_NAME
from config.backend.settings import Settings

pytestmark = pytest.mark.skipif(
    os.getenv("FINDIE_INTEGRATION") != "1",
    reason="requires disposable migrated PostgreSQL databases",
)
ORIGIN = "http://127.0.0.1:5173"
IMAGE = (
    Path(__file__).parents[3] / "frontend/e2e/fixtures/sample-item.jpg"
).read_bytes()


def test_publish_claim_chat_and_return():
    nonce = uuid4().hex
    admin_email = f"admin-{nonce}@example.test"
    app = create_app(
        Settings(
            maintenance_enabled=False,
            admin_emails=admin_email,
            revision="a" * 64,
            dimensions=2,
            image_search_enabled=True,
        )
    )

    with TestClient(app, base_url=ORIGIN) as http:

        async def create_sessions():
            users = {}
            for key in ("owner", "seeker", "admin"):
                async with app.state.session_factory() as session:
                    service = AuthenticationService(session, app.state.settings)
                    user, token = await service.sign_in(
                        {
                            "sub": f"{key}-{nonce}",
                            "email_verified": True,
                            "email": f"{key}-{nonce}@example.test",
                            "name": key,
                        }
                    )
                    users[key] = (str(user.id), token)
            return users

        users = http.portal.call(create_sessions)

        class Storage:
            configured = True
            bucket = "test"
            objects = {}

            async def put(self, record, body):
                self.objects[record.object_key] = body

            async def read(self, record):
                return self.objects[record.object_key]

        storage = Storage()
        app.state.storage = storage
        output = b"synthetic-redacted-output"

        async def redact(body, mime):
            assert bytes(body) == IMAGE and mime == "image/jpeg"
            return output, {
                "sha256": sha256(output).hexdigest(),
                "contentType": "image/jpeg",
                "width": 4,
                "height": 4,
                "sensitiveRegions": [],
            }

        app.state.ai.redact = redact

        async def embed(value, *, query=False):
            return [1.0, 0.5]

        async def embed_image(value):
            return [1.0, 0.5]

        async def private_embedding(body, mime, *, ocr=True):
            return {
                "modelId": app.state.settings.model_id,
                "modelRevision": app.state.settings.revision,
                "dimensions": 2,
                "vector": [1.0, 0.5],
                "sourceSha256": sha256(body).hexdigest(),
                "ocr": {"text": "privateocrfixture"},
            }

        async def ready():
            return True

        app.state.ai.ollama.embed = embed
        app.state.ai.ollama.embed_image = embed_image
        app.state.ai.original_embedding = private_embedding
        app.state.ai.probe = ready
        maintenance = Maintenance(app)

        def as_user(actor):
            http.cookies.set(COOKIE_NAME, users[actor][1])
            response = http.get("/api/auth/csrf")
            assert response.status_code == 200
            return response.json()["token"]

        csrf = {key: as_user(key) for key in users}

        def send(actor, method, path, expected, payload=None, *, key=None, raw=None):
            http.cookies.set(COOKIE_NAME, users[actor][1])
            headers = {
                "X-CSRF-TOKEN": csrf[actor],
                "Idempotency-Key": str(key or uuid4()),
            }
            if raw is not None:
                headers["Content-Type"] = "image/jpeg"
            result = http.request(
                method, path, headers=headers, json=payload, content=raw
            )
            assert result.status_code == expected, f"{method} {path}: {result.text}"
            return result

        assert http.get("/health/ready").status_code == 200
        body = {
            "content": {
                "title": "Ví",
                "publicDescription": "Ví màu xanh",
                "foundArea": "Thư viện",
                "foundTimePrecision": "unknown",
                "verificationQuestions": ["Màu gì?"],
            },
            "custody": {"kind": "person"},
        }
        key = uuid4()
        item = send("owner", "POST", "/api/items", 201, body, key=key).json()
        assert (
            send("owner", "POST", "/api/items", 201, body, key=key).json()["id"]
            == item["id"]
        )
        base = f"/api/items/{item['id']}"
        send(
            "owner",
            "PUT",
            f"{base}/publication",
            409,
            {"rowVersion": item["rowVersion"], "state": "published"},
        )
        job = send(
            "owner", "POST", f"{base}/images?position=1", 202, raw=IMAGE
        ).headers["Location"]
        for _ in range(25):
            response = http.get(job)
            if response.status_code != 202:
                break
            time.sleep(0.02)
        assert response.status_code == 200, response.text
        image = response.json()
        assert image["processingState"] == "needs_review" and list(
            storage.objects.values()
        ) == [output]
        detail = send("owner", "GET", base, 200).json()
        assert detail["pendingImageUrl"] == image["previewUrl"]
        assert detail["images"] == []
        mine = send("owner", "GET", "/api/items?scope=mine", 200).json()["items"]
        assert next(item for item in mine if item["id"] == detail["id"])[
            "pendingImageUrl"
        ] == image["previewUrl"]
        send("seeker", "GET", base, 404)
        send("seeker", "GET", image["previewUrl"], 404)
        send(
            "owner",
            "POST",
            f"{base}/images/{image['id']}/review",
            200,
            {"contentVersion": image["contentVersion"], "decision": "approved"},
        )
        item = send("owner", "GET", base, 200).json()
        assert item["pendingImageUrl"] is None
        item = send(
            "owner",
            "PUT",
            f"{base}/publication",
            200,
            {"rowVersion": item["rowVersion"], "state": "published"},
        ).json()
        assert send("seeker", "GET", image["previewUrl"], 200).content == output

        async def drain_index():
            while await maintenance.index_one():
                pass

        http.portal.call(drain_index)
        search_job = send(
            "seeker", "POST", "/api/search", 202, {"text": "Ví xanh"}
        ).headers["Location"]
        for _ in range(50):
            result = http.get(search_job)
            if result.status_code != 202:
                break
            time.sleep(0.02)
        assert result.status_code == 200, result.text
        assert item["id"] in {row["item"]["id"] for row in result.json()["items"]}

        save = http.post(
            "/api/saved-searches",
            files={"text": (None, "Ví xanh")},
            headers={"X-CSRF-TOKEN": csrf["seeker"], "Idempotency-Key": str(uuid4())},
        )
        assert save.status_code == 202, save.text
        for _ in range(25):
            result = http.get(save.headers["Location"])
            if result.status_code != 202:
                break
            time.sleep(0.02)
        assert result.status_code == 200, result.text
        saved_search = result.json()
        http.portal.call(maintenance.saved_one)
        matches = send("seeker", "GET", "/api/saved-searches", 200).json()[0]["matches"]
        assert item["id"] in {row["itemId"] for row in matches}
        send(
            "seeker",
            "PUT",
            f"/api/saved-searches/{saved_search['id']}/matches/{item['id']}/read",
            204,
        )
        saved = send("seeker", "GET", "/api/saved-searches", 200).json()[0]
        assert any(
            row["itemId"] == item["id"] and row["readAt"] for row in saved["matches"]
        )

        async def check_reindex():
            async with app.state.search_session_factory() as session:
                previous = (
                    await session.execute(
                        text(
                            "SELECT embedding::text FROM ai_documents WHERE item_id=:id AND processing_profile='image-v1'"
                        ),
                        {"id": item["id"]},
                    )
                ).scalar_one()
                await session.execute(
                    text(
                        "UPDATE ai_documents SET search_terms=to_tsvector('simple','privateocrfixture') "
                        "WHERE item_id=:id AND processing_profile='text-v1'"
                    ),
                    {"id": item["id"]},
                )
                await session.commit()
            await rebuild(app)
            async with app.state.search_session_factory() as session:
                rows = dict(
                    (
                        await session.execute(
                            text(
                                "SELECT processing_profile,embedding::text FROM ai_documents WHERE item_id=:id"
                            ),
                            {"id": item["id"]},
                        )
                    ).all()
                )
                assert rows["image-v1"] == previous and "text-v1" in rows
                assert (
                    await session.scalar(
                        text(
                            "SELECT count(*) FROM ai_documents WHERE search_terms @@ to_tsquery('privateocrfixture')"
                        )
                    )
                    == 0
                )

        http.portal.call(check_reindex)
        image_query = send(
            "seeker", "POST", "/api/search/image", 202, raw=IMAGE
        ).headers["Location"]
        for _ in range(25):
            result = http.get(image_query)
            if result.status_code != 202:
                break
            time.sleep(0.02)
        assert result.status_code == 200, result.text
        assert item["id"] in {row["item"]["id"] for row in result.json()["items"]}
        question = send("seeker", "GET", f"{base}/verification-questions", 200).json()
        claim = send(
            "seeker",
            "POST",
            f"{base}/claims",
            201,
            {
                "contentVersion": question["contentVersion"],
                "answers": [{"slot": 1, "answerText": "xanh"}],
            },
        ).json()
        chat = f"/api/conversations/{claim['id']}"
        send("seeker", "GET", chat, 404)
        send(
            "owner",
            "POST",
            f"/api/claims/{claim['id']}/decision",
            200,
            {"decision": "approved"},
        )
        send("admin", "GET", chat, 404)
        with pytest.raises(WebSocketDisconnect):
            with http.websocket_connect(
                "/api/ws",
                headers={
                    "Origin": "https://foreign.example",
                    "Cookie": f"{COOKIE_NAME}={users['seeker'][1]}",
                },
            ):
                pass

        with http.websocket_connect(
            "/api/ws",
            headers={"Origin": ORIGIN, "Cookie": f"{COOKIE_NAME}={users['seeker'][1]}"},
        ) as socket:
            assert socket.receive_json() == {"type": "ready"}
            message = {
                "clientMessageId": str(uuid4()),
                "body": "Bạn có thể nhận đồ ở thư viện.",
            }
            saved = send("owner", "POST", chat + "/messages", 200, message).json()
            event = socket.receive_json()
            assert event["type"] == "message" and event["message"]["id"] == saved["id"]
            assert (
                send("owner", "POST", chat + "/messages", 200, message).json() == saved
            )
            assert send("seeker", "GET", chat + "/messages?after=0", 200).json()[
                "items"
            ] == [saved]
            unread = send(
                "seeker", "POST", "/api/notifications/summary", 200, {"readAfter": {}}
            ).json()
            assert unread["conversations"][0]["unreadCount"] == 1
            read = send(
                "seeker",
                "POST",
                "/api/notifications/summary",
                200,
                {"readAfter": {claim["id"]: saved["sequence"]}},
            ).json()
            assert read["conversations"][0]["unreadCount"] == 0
            returned = send(
                "owner",
                "POST",
                f"{base}/return",
                201,
                {
                    "rowVersion": item["rowVersion"],
                    "confirmedPhysicalHandover": True,
                    "claimId": claim["id"],
                },
            )
            assert returned.json()["eventKind"] == "returned"
            assert socket.receive_json()["type"] == "item_returned"
            send(
                "seeker",
                "POST",
                chat + "/messages",
                409,
                {"clientMessageId": str(uuid4()), "body": "late"},
            )
            send(
                "admin",
                "POST",
                f"/api/admin/users/{users['seeker'][0]}/toggle-status",
                200,
                {},
            )
            assert socket.receive()["type"] == "websocket.close"
        send("seeker", "GET", "/api/users/me", 401)

        point = send(
            "admin",
            "POST",
            "/api/admin/points",
            201,
            {"name": "Hub", "publicAddress": "Phòng 101"},
        ).json()
        send(
            "admin",
            "POST",
            f"/api/admin/points/{point['id']}/staff",
            200,
            {"userEmail": admin_email, "canReceive": True, "canReturn": True},
        )
        second = send("owner", "POST", "/api/items", 201, body).json()
        target = f"/api/items/{second['id']}"
        intake = send(
            "owner",
            "POST",
            target + "/intake-requests",
            201,
            {"targetPointId": point["id"], "rowVersion": second["rowVersion"]},
        ).json()
        intake_path = f"/api/intake-requests/{intake['id']}/decision"
        decision = {
            "decision": "received",
            "rowVersion": second["rowVersion"],
            "confirmedPhysicalReceipt": True,
        }
        send("owner", "POST", intake_path, 403, decision)
        received = send("admin", "POST", intake_path, 200, decision).json()
        assert received["status"] == "received"
        send("admin", "POST", intake_path, 409, decision)
        send(
            "admin",
            "POST",
            target + "/return",
            201,
            {
                "rowVersion": received["itemRowVersion"],
                "confirmedPhysicalHandover": True,
                "verificationNote": "Đã xác minh",
            },
        )
        events = send("admin", "GET", target + "/custody-events", 200).json()["items"]
        assert {event["eventKind"] for event in events} == {
            "registered",
            "received",
            "returned",
        }
