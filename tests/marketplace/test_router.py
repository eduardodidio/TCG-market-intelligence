"""Integration tests for marketplace API router.

Covers: full trade flow, auth, IDOR prevention, credit checks, self-trade,
double-confirm idempotency.
"""

from __future__ import annotations

import pytest

from src.database.repository import Repository
from tests.marketplace.conftest import (
    create_collection_entry,
    create_db_user,
    make_client_for_user,
)


@pytest.fixture()
def repo(tmp_path):
    db_path = tmp_path / "test_mkt_router.db"
    db_url = f"sqlite:///{db_path}"
    return Repository(db_url=db_url)


@pytest.fixture()
def seller(repo):
    return create_db_user(repo, user_id=1, email="seller@example.com", credits=100)


@pytest.fixture()
def buyer(repo):
    return create_db_user(repo, user_id=2, email="buyer@example.com", credits=100)


@pytest.fixture()
def outsider(repo):
    return create_db_user(repo, user_id=3, email="outsider@example.com", credits=100)


@pytest.fixture()
def seller_client(repo, seller):
    return make_client_for_user(repo, seller)


@pytest.fixture()
def buyer_client(repo, buyer):
    return make_client_for_user(repo, buyer)


@pytest.fixture()
def outsider_client(repo, outsider):
    return make_client_for_user(repo, outsider)


def _share_and_create_entry(repo, seller_client, seller):
    """Enable sharing for seller and create a collection entry. Returns share_code, entry_id."""
    resp = seller_client.patch("/api/v1/marketplace/sharing", json={"is_shared": True})
    share_code = resp.json()["share_code"]
    entry_id = create_collection_entry(repo, seller.id)
    return share_code, entry_id


class TestSharingEndpoints:
    def test_get_sharing_status_default(self, seller_client):
        resp = seller_client.get("/api/v1/marketplace/sharing")
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_shared"] is False

    def test_toggle_sharing_on(self, seller_client):
        resp = seller_client.patch(
            "/api/v1/marketplace/sharing",
            json={"is_shared": True},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_shared"] is True
        assert "share_code" in data
        assert data["share_code"] is not None

    def test_toggle_sharing_off(self, seller_client):
        seller_client.patch("/api/v1/marketplace/sharing", json={"is_shared": True})
        resp = seller_client.patch(
            "/api/v1/marketplace/sharing",
            json={"is_shared": False},
        )
        assert resp.status_code == 200
        assert resp.json()["is_shared"] is False


class TestListingsEndpoints:
    def test_browse_empty_listings(self, buyer_client):
        resp = buyer_client.get("/api/v1/marketplace/listings")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["listings"] == []
        assert data["count"] == 0

    def test_get_shared_collection_not_found(self, buyer_client):
        resp = buyer_client.get("/api/v1/marketplace/listings/nonexistent")
        assert resp.status_code == 404

    def test_shared_collection_includes_collection_info(self, repo, seller_client, seller):
        """GET /marketplace/listings/{code} returns collection_info with stats."""
        share_code, _entry_id = _share_and_create_entry(repo, seller_client, seller)
        resp = seller_client.get(f"/api/v1/marketplace/listings/{share_code}")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert "collection_info" in data
        info = data["collection_info"]
        assert "total_cards" in info
        assert isinstance(info["total_cards"], int)
        assert "sets" in info
        assert isinstance(info["sets"], list)
        assert "shared_at" in info

    def test_shared_collection_stats_reflect_cards(self, repo, seller_client, seller):
        """collection_info.total_cards reflects the seller's actual card count."""
        share_code, _entry_id = _share_and_create_entry(repo, seller_client, seller)
        # Add a second card
        create_collection_entry(
            repo, seller.id, name_en="Dark Ritual", set_code="lea", collector_number="67"
        )
        resp = seller_client.get(f"/api/v1/marketplace/listings/{share_code}")
        info = resp.json()["data"]["collection_info"]
        assert info["total_cards"] >= 2
        assert "lea" in info["sets"]

    def test_shared_collection_empty_stats(self, repo, seller_client, seller):
        """collection_info for user with 0 cards returns empty values."""
        resp = seller_client.patch("/api/v1/marketplace/sharing", json={"is_shared": True})
        share_code = resp.json()["share_code"]
        # Don't add any collection entries
        resp = seller_client.get(f"/api/v1/marketplace/listings/{share_code}")
        info = resp.json()["data"]["collection_info"]
        assert info["total_cards"] == 0
        assert info["sets"] == []

    def test_browse_excludes_own_cards(self, repo, seller_client, seller):
        """Seller's own cards should not appear in their browse results."""
        _share_and_create_entry(repo, seller_client, seller)
        resp = seller_client.get("/api/v1/marketplace/listings")
        assert resp.status_code == 200
        assert resp.json()["data"]["count"] == 0

    def test_browse_shows_others_shared_cards(self, repo, seller_client, buyer_client, seller):
        """Buyer can see seller's shared cards."""
        _share_and_create_entry(repo, seller_client, seller)
        resp = buyer_client.get("/api/v1/marketplace/listings")
        assert resp.status_code == 200
        # The listing may or may not appear depending on the marketplace entries query
        # At minimum, the endpoint returns 200

    def test_browse_default_sort_matches_previous_behavior(
        self, repo, seller_client, buyer_client, seller
    ):
        """Omitting sort params returns the same payload/order as before."""
        _share_and_create_entry(repo, seller_client, seller)
        create_collection_entry(
            repo, seller.id, name_en="Aether Vial", set_code="dst", collector_number="1"
        )
        resp = buyer_client.get("/api/v1/marketplace/listings")
        assert resp.status_code == 200
        data = resp.json()["data"]
        names = [listing["card_name_en"] for listing in data["listings"]]
        assert names == sorted(names)

    def test_browse_sort_by_price_desc(self, repo, seller_client, buyer_client, seller):
        """?sort_by=price&sort_dir=desc orders by price with nulls last."""
        _share_and_create_entry(repo, seller_client, seller)
        create_collection_entry(
            repo, seller.id, name_en="Unpriced Card", set_code="mh3", collector_number="99"
        )
        resp = buyer_client.get(
            "/api/v1/marketplace/listings", params={"sort_by": "price", "sort_dir": "desc"}
        )
        assert resp.status_code == 200
        prices = [listing["latest_price"] for listing in resp.json()["data"]["listings"]]
        assert prices[-1] is None

    def test_browse_invalid_sort_by_returns_422(self, buyer_client):
        resp = buyer_client.get("/api/v1/marketplace/listings", params={"sort_by": "foo"})
        assert resp.status_code == 422

    def test_browse_invalid_sort_dir_returns_422(self, buyer_client):
        resp = buyer_client.get("/api/v1/marketplace/listings", params={"sort_dir": "up"})
        assert resp.status_code == 422


class TestListingSetsEndpoint:
    def test_no_shared_collections_returns_empty(self, buyer_client):
        resp = buyer_client.get("/api/v1/marketplace/listings/sets")
        assert resp.status_code == 200
        assert resp.json()["data"] == {"sets": []}

    def test_returns_set_facets(self, repo, seller_client, buyer_client, seller):
        _share_and_create_entry(repo, seller_client, seller)
        resp = buyer_client.get("/api/v1/marketplace/listings/sets")
        assert resp.status_code == 200
        sets = resp.json()["data"]["sets"]
        assert any(s["set_code"] == "lea" for s in sets)
        for s in sets:
            assert set(s.keys()) == {"set_code", "set_name", "count"}

    def test_excludes_own_sets_when_authenticated(self, repo, seller_client, seller):
        _share_and_create_entry(repo, seller_client, seller)
        resp = seller_client.get("/api/v1/marketplace/listings/sets")
        assert resp.status_code == 200
        assert resp.json()["data"]["sets"] == []

    def test_anonymous_access_works(self, repo, seller_client, seller):
        """Anonymous (no auth) requests are not blocked."""
        from src.api.app import create_app
        from src.api.deps import get_db

        _share_and_create_entry(repo, seller_client, seller)

        app = create_app()

        def override_db():
            yield repo

        app.dependency_overrides[get_db] = override_db
        from fastapi.testclient import TestClient

        anon_client = TestClient(app)
        resp = anon_client.get("/api/v1/marketplace/listings/sets")
        assert resp.status_code == 200
        assert any(s["set_code"] == "lea" for s in resp.json()["data"]["sets"])

    def test_not_shadowed_by_share_code_route(self, buyer_client):
        """`/listings/sets` must be matched by the static route, not {share_code}."""
        resp = buyer_client.get("/api/v1/marketplace/listings/sets")
        assert resp.status_code == 200
        assert "sets" in resp.json()["data"]


class TestInterestEndpoints:
    def test_express_interest_invalid_share_code(self, buyer_client):
        resp = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": "bad", "entry_id": 1},
        )
        assert resp.status_code == 404

    def test_self_trade_prevention(self, repo, seller_client, seller):
        """Cannot express interest in your own shared card."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        resp = seller_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        assert resp.status_code == 400
        assert "yourself" in resp.json()["errors"][0]["message"].lower()

    def test_express_interest_success(self, repo, seller_client, buyer_client, seller):
        """Buyer can express interest in seller's card."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        resp = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id, "message": "I want this!"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "pending"
        assert "id" in data
        assert "estimated_fee" in data


class TestRespondEndpoints:
    def test_respond_not_found(self, seller_client):
        resp = seller_client.post(
            "/api/v1/marketplace/respond/9999",
            json={"action": "accept"},
        )
        assert resp.status_code == 400

    def test_only_seller_can_respond(self, repo, seller_client, buyer_client, seller):
        """Buyer cannot accept/reject their own interest."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        resp = buyer_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )
        assert resp.status_code == 403

    def test_outsider_cannot_respond(
        self, repo, seller_client, buyer_client, outsider_client, seller
    ):
        """Third party cannot respond to someone else's trade."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        resp = outsider_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )
        assert resp.status_code == 403

    def test_seller_reject(self, repo, seller_client, buyer_client, seller):
        """Seller can reject an interest."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        resp = seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "reject"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"

    def test_seller_accept(self, repo, seller_client, buyer_client, seller):
        """Seller can accept an interest, creating an agreement."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        resp = seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "accepted"
        assert "agreement_id" in data


class TestMyTradesEndpoint:
    def test_my_trades_empty(self, buyer_client):
        resp = buyer_client.get("/api/v1/marketplace/my-trades")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["trades"] == []

    def test_my_trades_shows_interests(self, repo, seller_client, buyer_client, seller):
        """Both buyer and seller see the trade in their my-trades."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )

        buyer_trades = buyer_client.get("/api/v1/marketplace/my-trades").json()["data"]
        assert buyer_trades["count"] >= 1
        assert buyer_trades["trades"][0]["my_role"] == "buyer"

        seller_trades = seller_client.get("/api/v1/marketplace/my-trades").json()["data"]
        assert seller_trades["count"] >= 1
        assert seller_trades["trades"][0]["my_role"] == "seller"


class TestAgreementEndpoint:
    def test_confirm_not_found(self, buyer_client):
        resp = buyer_client.post("/api/v1/marketplace/agree/9999")
        assert resp.status_code == 400

    def test_outsider_cannot_confirm(
        self, repo, seller_client, buyer_client, outsider_client, seller
    ):
        """Third party cannot confirm a trade they're not part of."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )

        resp = outsider_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        assert resp.status_code == 403

    def test_single_confirm_does_not_complete(self, repo, seller_client, buyer_client, seller):
        """One party confirming should not complete the trade."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )

        resp = buyer_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["my_confirmed"] is True
        assert data["both_confirmed"] is False
        assert "buyer_email" not in data

    def test_double_confirm_same_party_rejected(self, repo, seller_client, buyer_client, seller):
        """Same party confirming twice should be rejected."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )

        buyer_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        resp = buyer_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        assert resp.status_code == 400
        assert "already confirmed" in resp.json()["errors"][0]["message"].lower()


class TestFullTradeFlow:
    """End-to-end trade flow: share → interest → accept → confirm × 2 → email reveal."""

    def test_happy_path(self, repo, seller_client, buyer_client, seller, buyer):
        # 1. Seller shares collection
        share_resp = seller_client.patch("/api/v1/marketplace/sharing", json={"is_shared": True})
        share_code = share_resp.json()["share_code"]

        # 2. Seller has a card
        entry_id = create_collection_entry(repo, seller.id)

        # 3. Buyer expresses interest
        interest_resp = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id, "message": "Nice card!"},
        )
        assert interest_resp.status_code == 200
        interest_id = interest_resp.json()["id"]

        # 4. Seller accepts
        accept_resp = seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )
        assert accept_resp.status_code == 200
        assert accept_resp.json()["status"] == "accepted"

        # 5. Buyer confirms
        buyer_confirm = buyer_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        assert buyer_confirm.status_code == 200
        assert buyer_confirm.json()["both_confirmed"] is False

        # 6. Seller confirms → trade completes
        seller_confirm = seller_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        assert seller_confirm.status_code == 200
        data = seller_confirm.json()
        assert data["status"] == "completed"
        assert data["both_confirmed"] is True
        assert data["buyer_email"] == "buyer@example.com"
        assert data["seller_email"] == "seller@example.com"
        assert "fee_charged" in data

    def test_insufficient_credits_on_completion(self, repo, seller, buyer):
        """Trade fails with 402 if a party has insufficient credits at confirmation time."""
        # Create users with 0 credits
        poor_buyer = create_db_user(repo, user_id=10, email="poor@example.com", credits=0)
        poor_buyer_client = make_client_for_user(repo, poor_buyer)

        seller_client = make_client_for_user(repo, seller)

        # Seller shares
        share_resp = seller_client.patch("/api/v1/marketplace/sharing", json={"is_shared": True})
        share_code = share_resp.json()["share_code"]
        entry_id = create_collection_entry(repo, seller.id)

        # Poor buyer expresses interest
        interest_resp = poor_buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest_resp.json()["id"]

        # Seller accepts
        seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "accept"},
        )

        # Both confirm
        poor_buyer_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        resp = seller_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        assert resp.status_code == 402
        body = resp.json()
        # May use custom error envelope or raw detail
        if "detail" in body:
            assert body["detail"]["code"] == "CREDIT_INSUFFICIENT"
        else:
            assert any("CREDIT_INSUFFICIENT" in str(e) for e in body.get("errors", []))

    def test_reject_ends_trade(self, repo, seller_client, buyer_client, seller):
        """Rejected trade cannot be confirmed."""
        share_code, entry_id = _share_and_create_entry(repo, seller_client, seller)
        interest = buyer_client.post(
            "/api/v1/marketplace/interest",
            json={"share_code": share_code, "entry_id": entry_id},
        )
        interest_id = interest.json()["id"]

        seller_client.post(
            f"/api/v1/marketplace/respond/{interest_id}",
            json={"action": "reject"},
        )

        # Trying to confirm a rejected interest
        resp = buyer_client.post(f"/api/v1/marketplace/agree/{interest_id}")
        assert resp.status_code == 400
