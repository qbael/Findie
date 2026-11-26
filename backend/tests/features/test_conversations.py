from types import SimpleNamespace

from backend.app.features.conversations.service import conversation_response


def test_conversation_title_uses_public_item_visibility():
    conversation = SimpleNamespace(claim_id="claim", created_at=None)
    claim = SimpleNamespace(
        item_id="item",
        claimant_user_id="owner",
        reviewer_user_id="holder",
        status="approved",
        source_custody_version=1,
    )
    item = SimpleNamespace(
        title="Chìa khóa",
        publication_state="published",
        lifecycle="active",
        custody_kind="person",
        holder_user_id="holder",
        custody_version=1,
    )
    row = (conversation, claim, item)
    assert conversation_response(row)["itemTitle"] == item.title

    item.publication_state = "hidden"
    assert conversation_response(row)["itemTitle"] is None

    item.publication_state = "published"
    item.lifecycle = "returned"
    assert conversation_response(row)["itemTitle"] is None
