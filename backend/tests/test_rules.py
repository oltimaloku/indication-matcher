"""Tests for the rules and the data they read. The only test file in the project."""

from __future__ import annotations

import pytest

from app.models import BuyerAccount, ClefAnswer, Contact, SellIndication
from app.rules import hard_rules
from app.rules.config import DEFAULT_CONFIG, RulesConfig
from app.rules.data import canned_scenario_ids, load_buyers, load_canned_answers, load_scenarios
from app.rules.doubts import OPEN_DOUBT, settle_open_doubts
from app.rules.questions import apply_answer, open_doubts, propose_questions
from app.rules.routing import NO_PIECE, PASSED, TICKET_BELOW_PIECE, evaluate_buyer, route
from app.rules.score import score_parts, total_score
from app.rules.split import plan, split

CFG = DEFAULT_CONFIG


def make_buyer(n: int = 1, **kw) -> BuyerAccount:
    base = dict(
        account_id=f"SF-ACC-{n:03d}", account_name=f"Test Buyer {n}", contact=Contact(name="A", title="B"),
        segment="secondary_fund", eligibility="qualified_purchaser", jurisdiction="US",
        ticket_min_usd=100_000, ticket_max_usd=400_000, crm_notes="11/01/26 test note",
    )
    return BuyerAccount(**{**base, **kw})


def make_indication(**kw) -> SellIndication:
    # Partial fills on (piece minimum US$25k), so the ticket rule leaves the test buyers alone unless a test says so.
    base = dict(issuer="Lambda", pps=40.0, quantity=25_000, share_type="common", transaction_type="direct",
                partial_fill_allowed=True)
    return SellIndication(**{**base, **kw})


def strong(**override) -> dict[str, ClefAnswer]:
    answers = {
        "issuer_interest": ClefAnswer.from_noul(0.9),
        "structure_fit": ClefAnswer.from_choice({"fits": 0.9, "mismatch": 0.03, "unknown": 0.07}),
        "share_type_fit": ClefAnswer.from_noul(0.9),
        "price_fit": ClefAnswer.from_choice({"in_range": 0.85, "borderline": 0.1, "out_of_range": 0.02, "no_price_stated": 0.03}),
        "ticket_fit": ClefAnswer.from_noul(0.9),
        "readiness": ClefAnswer.from_score({"0": 0, "1": 0.02, "2": 0.08, "3": 0.5, "4": 0.4}),
    }
    return {**answers, **override}


# --- Clef answer shape ------------------------------------------------------


def test_noul_confidence_is_distance_from_a_coin_flip():
    assert ClefAnswer.from_noul(0.2).confidence == pytest.approx(0.8)
    assert ClefAnswer.from_noul(0.2).value is False
    assert ClefAnswer.from_raw("readiness", {"score": 3, "probabilities": {"active": 0.7, "urgent": 0.3}}).value == 3


# --- Hard rules -------------------------------------------------------------


def test_minimum_transaction_excludes_everyone():
    small = make_indication(pps=10.0, quantity=2_000)  # US$20,000
    e = evaluate_buyer(small, make_buyer(), strong())
    assert e.status == "excluded" and "minimum" in e.reasons[0]


def test_non_accredited_always_excluded():
    e = evaluate_buyer(make_indication(), make_buyer(eligibility="non_accredited"), strong())
    assert e.status == "excluded" and e.reasons == ["Not an accredited investor"]


def test_qualified_purchaser_required():
    ind = make_indication(requires_qualified_purchaser=True)
    assert evaluate_buyer(ind, make_buyer(eligibility="accredited_investor"), strong()).status == "excluded"
    assert evaluate_buyer(ind, make_buyer(eligibility="qualified_purchaser"), strong()).status == "suggested"


def test_exclusion_list():
    ind = make_indication(excluded_account_ids=["SF-ACC-001"])
    e = evaluate_buyer(ind, make_buyer(1), strong())
    assert e.status == "excluded" and "exclusion list" in e.reasons[0]


def test_canadian_non_permitted_client_is_flagged_not_excluded():
    e = evaluate_buyer(make_indication(), make_buyer(jurisdiction="CA", canadian_permitted_client=False), strong())
    assert e.status == "suggested" and hard_rules.NEEDS_SUITABILITY_CHECK in e.flags
    e = evaluate_buyer(make_indication(), make_buyer(jurisdiction="CA", canadian_permitted_client=True), strong())
    assert hard_rules.NEEDS_SUITABILITY_CHECK not in e.flags


def test_high_confidence_mismatch_is_not_a_fit_with_reason():
    fund_only = strong(structure_fit=ClefAnswer.from_choice({"fits": 0.05, "mismatch": 0.9, "unknown": 0.05}))
    e = evaluate_buyer(make_indication(), make_buyer(ticket_max_usd=3_000_000), fund_only)
    assert e.status == "not_a_fit" and "Structure does not fit" in e.reasons[0]


# --- Ticket size: a rule from the record -----------------------------------


def test_ticket_below_the_piece_minimum_is_not_a_fit_and_never_asked():
    ind = make_indication(pps=310.0, quantity=5_000, min_partial_usd=250_000)  # US$1.55M, pieces of US$250k+
    small = make_buyer(4, ticket_max_usd=150_000)
    # Clef says the ticket fits and is unsure of the price: neither matters, the record decides.
    answers = strong(ticket_fit=ClefAnswer.from_noul(0.95), price_fit=UNSURE_PRICE["price_fit"])
    e = evaluate_buyer(ind, small, answers)
    assert e.status == "not_a_fit" and TICKET_BELOW_PIECE in e.flags
    assert "US$150,000" in e.reasons[0] and "US$250,000" in e.reasons[0]
    assert e.answers["ticket_fit"].p("yes") == pytest.approx(0.95) and e.score is not None  # kept in the trail
    assert propose_questions(ind, [small], route(ind, [small], {small.account_id: answers}, CFG), CFG) == []
    assert evaluate_buyer(ind, make_buyer(4, ticket_max_usd=250_000), strong()).status == "suggested"


def test_without_partial_fills_the_ticket_must_cover_the_whole_indication():
    ind = make_indication(partial_fill_allowed=False)  # US$1,000,000 in one piece
    assert evaluate_buyer(ind, make_buyer(ticket_max_usd=400_000), strong()).status == "not_a_fit"
    assert evaluate_buyer(ind, make_buyer(ticket_max_usd=1_000_000), strong()).status == "suggested"


# --- An unanswered doubt is never shown as suggested ------------------------

DOUBTFUL_PRICE = strong(price_fit=ClefAnswer.from_choice(
    {"in_range": 0.6, "borderline": 0.2, "out_of_range": 0.1, "no_price_stated": 0.1}))


def test_open_doubt_on_a_suggested_buyer_becomes_needs_look_and_leaves_the_split():
    ind = make_indication(pps=40.0, quantity=25_000, min_partial_usd=100_000)  # US$1M
    buyers = [make_buyer(1, ticket_max_usd=600_000), make_buyer(2, ticket_max_usd=600_000)]
    answers = {"SF-ACC-001": DOUBTFUL_PRICE, "SF-ACC-002": strong()}
    routed = route(ind, buyers, answers, CFG)
    assert {e.account_id for e in routed if e.status == "suggested"} == {"SF-ACC-001", "SF-ACC-002"}
    settled = {e.account_id: e for e in settle_open_doubts(ind, buyers, routed, CFG)}
    doubtful, clear = settled["SF-ACC-001"], settled["SF-ACC-002"]
    assert doubtful.status == "needs_look" and OPEN_DOUBT in doubtful.flags
    assert doubtful.reasons[0].startswith("Open doubt") and "US$40.00" in doubtful.reasons[0]
    assert doubtful.allocation_usd is None and doubtful.rank is None
    # The split is recomputed: the clear buyer is now first and takes up to its top ticket.
    assert clear.status == "suggested" and clear.rank == 1 and clear.allocation_usd == 600_000
    assert {e.account_id: e.status for e in routed}["SF-ACC-001"] == "suggested"  # route() output is untouched


def test_an_answered_doubt_keeps_the_status_the_answer_gives():
    ind = make_indication()
    buyers = [make_buyer(1)]
    in_range = apply_answer({"SF-ACC-001": DOUBTFUL_PRICE}, "SF-ACC-001",
                            propose_questions(ind, buyers, route(ind, buyers, {"SF-ACC-001": DOUBTFUL_PRICE}, CFG),
                                              CFG)[0].effects["In range"])
    settled = settle_open_doubts(ind, buyers, route(ind, buyers, in_range, CFG), CFG)
    assert settled[0].status == "suggested" and settled[0].allocation_usd


def test_doubts_are_uncapped_but_questions_stop_at_three():
    ind = make_indication()
    buyers = [make_buyer(n, ticket_max_usd=400_000) for n in range(1, 6)]
    routed = route(ind, buyers, {b.account_id: DOUBTFUL_PRICE for b in buyers}, CFG)
    assert len(open_doubts(ind, buyers, routed, CFG)) == 5
    assert len(propose_questions(ind, buyers, routed, CFG)) == 3
    assert all(e.status == "needs_look" for e in settle_open_doubts(ind, buyers, routed, CFG))


# --- Score ------------------------------------------------------------------


@pytest.mark.parametrize("plus", [False, True])
def test_score_parts_add_up_and_show_the_tie_breaker(plus):
    buyer = make_buyer(is_clarity_plus=plus, closed_volume_12m_usd=600_000 if plus else 0)
    parts = score_parts(strong(), buyer, CFG)
    assert parts["clarity_plus"] == (CFG.clarity_plus_bonus if plus else 0)
    e = evaluate_buyer(make_indication(), buyer, strong())
    assert e.score == pytest.approx(sum(e.score_parts.values()), abs=0.01) == total_score(parts)
    perfect = {q: ClefAnswer.certain(q, v) for q, v in
               [("issuer_interest", True), ("structure_fit", "fits"), ("share_type_fit", True),
                ("price_fit", "in_range"), ("ticket_fit", True), ("readiness", 4)]}
    assert total_score(score_parts(perfect, make_buyer(is_clarity_plus=True), CFG)) == pytest.approx(100)


# --- Needs a human look -----------------------------------------------------

UNSURE_PRICE = strong(
    issuer_interest=ClefAnswer.from_noul(0.55),
    price_fit=ClefAnswer.from_choice({"in_range": 0.2, "borderline": 0.38, "out_of_range": 0.3, "no_price_stated": 0.12}),
    readiness=ClefAnswer.from_score({"0": 0.45, "1": 0.3, "2": 0.15, "3": 0.08, "4": 0.02}),
)


UNSURE_PRICE_READY = {**UNSURE_PRICE, "readiness": strong()["readiness"]}


def test_large_buyer_with_low_confidence_needs_a_look():
    e = evaluate_buyer(make_indication(), make_buyer(ticket_max_usd=5_000_000), UNSURE_PRICE_READY)
    assert e.status == "needs_look"
    assert "price fit" in e.reasons[0] and "0.38" in e.reasons[0]


def test_paused_buyer_is_never_suggested():
    paused = strong(readiness=ClefAnswer.from_score({"0": 0.3, "1": 0.45, "2": 0.2, "3": 0.05, "4": 0}))
    small = evaluate_buyer(make_indication(), make_buyer(ticket_max_usd=200_000), paused)
    assert small.status == "not_a_fit" and small.score >= DEFAULT_CONFIG.suggest_min_score
    assert "paused or dormant" in small.reasons[0]
    large = evaluate_buyer(make_indication(), make_buyer(ticket_max_usd=5_000_000), paused)
    assert large.status == "needs_look" and "readiness" in large.reasons[0]


def test_small_buyer_with_the_same_doubt_is_dropped():
    e = evaluate_buyer(make_indication(), make_buyer(ticket_max_usd=200_000), UNSURE_PRICE)
    assert e.status == "not_a_fit"


# --- Split ------------------------------------------------------------------


def test_partial_fill_split_respects_minimums_and_whole_shares():
    ind = make_indication(pps=33.0, quantity=30_000, partial_fill_allowed=True, min_partial_usd=150_000)  # US$990,000
    ranked = [make_buyer(1, ticket_max_usd=400_000), make_buyer(2, ticket_max_usd=100_000),
              make_buyer(3, ticket_max_usd=520_000), make_buyer(4, ticket_max_usd=900_000)]
    shares = split(ind, ranked, CFG)
    assert "SF-ACC-002" not in shares  # US$100k is under the US$150k piece minimum
    assert sum(shares.values()) <= ind.quantity
    for n in shares.values():
        assert n * ind.pps >= 150_000
    assert shares["SF-ACC-001"] == 12_121  # floor(400,000 / 33)
    # Buyer 3 could take 15,757 shares but that would strand 2,122 (under the minimum); it takes less.
    assert sum(shares.values()) == ind.quantity


def test_no_partial_fills_goes_whole_to_first_buyer_who_can_take_it():
    ind = make_indication(partial_fill_allowed=False)  # US$1,000,000
    ranked = [make_buyer(1, ticket_max_usd=400_000), make_buyer(2, ticket_max_usd=2_000_000)]
    assert split(ind, ranked, CFG) == {"SF-ACC-002": ind.quantity}


def test_no_piece_is_below_the_buyers_own_minimum_ticket():
    # SC-01's shape: US$1.55M, piece minimum US$250k. The second buyer's own minimum is US$400k.
    ind = make_indication(pps=310.0, quantity=5_000, min_partial_usd=250_000)
    ranked = [make_buyer(1, ticket_min_usd=250_000, ticket_max_usd=1_200_000),
              make_buyer(2, ticket_min_usd=400_000, ticket_max_usd=750_000),
              make_buyer(3, ticket_min_usd=300_000, ticket_max_usd=500_000)]
    shares, why = plan(ind, ranked, CFG)
    buyers = {b.account_id: b for b in ranked}
    for aid, n in shares.items():
        assert n * ind.pps >= max(buyers[aid].ticket_min_usd, 250_000)
    # 1,130 shares (US$350,300) were left: under buyer 2's US$400k minimum. Buyer 1 gives up 1,291 shares so
    # buyer 2 gets exactly its minimum, and every piece stays at or above its own minimum.
    assert shares == {"SF-ACC-001": 2_579, "SF-ACC-002": 1_291, "SF-ACC-003": 1_130}
    assert sum(shares.values()) == ind.quantity and not why
    # With no room to give (buyer 1's own minimum is its whole piece), buyer 2 stays out, with the plain reason.
    tight = [make_buyer(1, ticket_min_usd=1_200_000, ticket_max_usd=1_300_000), *ranked[1:]]
    shares, why = plan(ind, tight, CFG)
    assert "SF-ACC-002" not in shares and "400,000" in why["SF-ACC-002"]


def test_a_suggested_buyer_with_no_valid_piece_shows_no_allocation_and_a_reason():
    ind = make_indication(pps=40.0, quantity=25_000, min_partial_usd=100_000)  # US$1M
    # The first buyer's own minimum is the whole indication, so it has no room to give.
    buyers = [make_buyer(1, ticket_min_usd=1_000_000, ticket_max_usd=1_000_000),
              make_buyer(2, ticket_min_usd=200_000, ticket_max_usd=600_000)]
    routed = {e.account_id: e for e in route(ind, buyers, {b.account_id: strong() for b in buyers}, CFG)}
    assert routed["SF-ACC-001"].allocation_usd == 1_000_000
    second = routed["SF-ACC-002"]
    assert second.status == "suggested" and second.allocation_usd is None and NO_PIECE in second.flags
    assert second.reasons[-1].startswith("No piece in the split:")


def test_a_buyer_who_passed_leaves_the_split_and_stated_amounts_go_first():
    ind = make_indication(pps=310.0, quantity=5_000, min_partial_usd=250_000)  # US$1.55M
    buyers = [make_buyer(1, ticket_min_usd=250_000, ticket_max_usd=1_500_000),
              make_buyer(2, ticket_min_usd=400_000, ticket_max_usd=750_000),
              make_buyer(3, ticket_min_usd=300_000, ticket_max_usd=500_000)]
    answers = {b.account_id: strong() for b in buyers}
    after = {e.account_id: e for e in route(ind, buyers, answers, CFG, passed={"SF-ACC-001"},
                                            amounts={"SF-ACC-002": 400_000})}
    assert after["SF-ACC-001"].status == "suggested"  # the rules' status stays in the trail
    assert PASSED in after["SF-ACC-001"].flags and after["SF-ACC-001"].allocation_usd is None
    assert after["SF-ACC-002"].allocation_shares == 1_290  # floor(400,000 / 310): the stated amount
    assert after["SF-ACC-003"].allocation_usd == pytest.approx(1_612 * 310.0)  # its top ticket, US$500k


# --- Rep questions ----------------------------------------------------------


def test_question_proposer_finds_the_fact_that_moves_a_buyer():
    ind = make_indication()
    buyers = [make_buyer(7, ticket_max_usd=5_000_000, crm_notes="11/04/26 IC paused unless priced 15% below last round\n10/01/26 hello")]
    answers = {"SF-ACC-007": UNSURE_PRICE_READY}
    questions = propose_questions(ind, buyers, route(ind, buyers, answers, CFG), CFG)
    assert len(questions) == 1
    q = questions[0]
    assert q.account_id == "SF-ACC-007" and "15% below last round" in q.quote
    assert 2 <= len(q.options) <= 3 and "suggested" in q.changes
    rerun = route(ind, buyers, apply_answer(answers, q.account_id, q.effects["In range"]), CFG)
    assert rerun[0].status == "suggested"


def test_at_most_three_questions():
    ind = make_indication()
    buyers = [make_buyer(n, ticket_max_usd=5_000_000) for n in range(1, 6)]
    answers = {b.account_id: UNSURE_PRICE_READY for b in buyers}
    assert len(propose_questions(ind, buyers, route(ind, buyers, answers, CFG), CFG)) == 3


# --- The data ---------------------------------------------------------------


def test_data_is_consistent():
    buyers = load_buyers()
    ids = {b.account_id for b in buyers}
    assert len(buyers) == 30 == len(ids)
    for b in buyers:
        assert b.is_clarity_plus == (b.closed_volume_12m_usd >= 500_000), b.account_id
        assert len(b.crm_notes.split()) <= 150, b.account_id
    scenarios = load_scenarios()
    assert len(scenarios) == 8 and sum(s.split == "tune" for s in scenarios.values()) == 2
    for s in scenarios.values():
        sets = [set(s.expected_suggested), set(s.expected_needs_look), set(s.expected_excluded)]
        assert all(x <= ids for x in sets), s.id
        assert not (sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2]), s.id
        assert s.indication.expiry_date > s.as_of


@pytest.mark.parametrize("scenario_id", sorted(load_scenarios()))
def test_hard_rules_give_the_expected_exclusions(scenario_id):
    s = load_scenarios()[scenario_id]
    excluded = {b.account_id for b in load_buyers() if hard_rules.hard_rule_reasons(s.indication, b, CFG)}
    assert excluded == set(s.expected_excluded)


@pytest.mark.parametrize("scenario_id", canned_scenario_ids())
def test_canned_scenarios_route_as_expected(scenario_id):
    s = load_scenarios()[scenario_id]
    evaluations = route(s.indication, list(load_buyers()), load_canned_answers(scenario_id), CFG)
    got = lambda status: {e.account_id for e in evaluations if e.status == status}
    assert got("suggested") == set(s.expected_suggested)
    assert got("needs_look") == set(s.expected_needs_look)
    assert got("excluded") == set(s.expected_excluded)
    assert sum(e.allocation_usd or 0 for e in evaluations) <= s.indication.total_value_usd


def test_config_is_tunable():
    strict = RulesConfig(suggest_min_score=95)
    assert evaluate_buyer(make_indication(), make_buyer(), strong(), strict).status == "not_a_fit"


# --- Second stage: the reader's shortlist and the merge -------------------------------------------------------

from app.rules import reader as rr  # noqa: E402
from app.rules.config import ReaderConfig  # noqa: E402


def _items(ind, pairs):
    return [(b.account_id, evaluate_buyer(ind, b, a, CFG), b) for b, a in pairs]


def test_shortlist_reads_suggested_near_bar_and_large_never_excluded():
    ind = make_indication(excluded_account_ids=["SF-ACC-004"])
    weak = strong(issuer_interest=ClefAnswer.from_noul(0.35), price_fit=ClefAnswer.from_choice(
        {"in_range": 0.1, "borderline": 0.2, "out_of_range": 0.1, "no_price_stated": 0.6}))
    far = strong(issuer_interest=ClefAnswer.from_noul(0.05), readiness=ClefAnswer.from_score({"0": 0.1, "1": 0.2, "2": 0.7}))
    pairs = [
        (make_buyer(1), strong()),  # suggested
        (make_buyer(2, ticket_max_usd=2_000_000), weak),  # large, some interest
        (make_buyer(3), far),  # far below the bar, small
        (make_buyer(4), strong()),  # on the exclusion list
        (make_buyer(5, ticket_max_usd=20_000), strong()),  # top ticket below the piece minimum
    ]
    d = rr.shortlist(_items(ind, pairs), CFG, ReaderConfig())
    assert d["SF-ACC-001"] == {"read": True, "why": "suggested after the filter"}
    assert d["SF-ACC-002"]["read"] and "within 10 of the bar" in d["SF-ACC-002"]["why"]  # score 64
    assert "large buyer" in rr.shortlist(_items(ind, pairs), CFG, ReaderConfig(score_margin=0))["SF-ACC-002"]["why"]
    assert not d["SF-ACC-003"]["read"]
    assert d["SF-ACC-004"] == {"read": False, "why": "a hard rule excluded this buyer"}
    assert not d["SF-ACC-005"]["read"] and "top ticket" in d["SF-ACC-005"]["why"]
    assert set(d) == {f"SF-ACC-00{i}" for i in range(1, 6)}  # every buyer has a recorded decision


def test_shortlist_near_the_bar_and_the_cap():
    ind = make_indication()
    near = strong(issuer_interest=ClefAnswer.from_noul(0.3))  # a small buyer scored a point under 70
    e = evaluate_buyer(ind, make_buyer(9), near)
    assert e.status == "not_a_fit" and 60 <= e.score < 70
    assert rr.shortlist([("SF-ACC-009", e, make_buyer(9))], CFG, ReaderConfig())["SF-ACC-009"]["read"]
    assert not rr.shortlist([("SF-ACC-009", e, make_buyer(9))], CFG, ReaderConfig(score_margin=0))["SF-ACC-009"]["read"]
    many = _items(ind, [(make_buyer(i), strong()) for i in range(1, 6)])
    d = rr.shortlist(many, CFG, ReaderConfig(max_buyers=3))
    assert len(rr.to_read(d)) == 3 and sum("over the cap" in x["why"] for x in d.values()) == 2


def test_merge_uses_checked_quotes_and_keeps_stage_one_otherwise():
    notes = "10/02/26 Will take Lambda only below $35/sh.\n11/01/26 IC paused all new deals."
    stage_one = {"SF-ACC-001": strong()}
    reply = {"SF-ACC-001": {
        "price_fit": {"option": "out_of_range", "confidence": "high", "quote": "Will take Lambda only below $35/sh."},
        "readiness": {"option": "paused", "confidence": "high", "quote": "IC paused all deals"},  # not word for word
        "share_type_fit": {"option": "no", "confidence": "medium", "quote": "not stated"},  # no quote: stays
        "structure_fit": {"option": "unknown", "confidence": "low", "quote": "not stated"},  # silence is the answer
        "ticket_fit": {"option": "maybe", "confidence": "high", "quote": "Lambda"},  # not an option
    }}
    merged, trail = rr.merge(stage_one, reply, {"SF-ACC-001": notes}, ReaderConfig())
    m, t = merged["SF-ACC-001"], trail["SF-ACC-001"]
    price = m["price_fit"]
    assert price.value == "out_of_range" and price.source == "reader" and price.stated_confidence == "high"
    assert price.p("out_of_range") == pytest.approx(0.90) and sum(price.probabilities.values()) == pytest.approx(1.0)
    assert t["price_fit"]["used"] and t["price_fit"]["stage_one"]["value"] == "in_range"  # stage one kept beside it
    assert m["readiness"] is stage_one["SF-ACC-001"]["readiness"] and "not found" in t["readiness"]["why"]
    assert m["share_type_fit"] is stage_one["SF-ACC-001"]["share_type_fit"] and not t["share_type_fit"]["used"]
    assert m["structure_fit"].value == "unknown" and m["structure_fit"].quote == "not stated"
    assert m["ticket_fit"] is stage_one["SF-ACC-001"]["ticket_fit"] and not t["ticket_fit"]["used"]
    assert m["issuer_interest"] is stage_one["SF-ACC-001"]["issuer_interest"]  # not answered: unchanged


def test_merged_answers_route_through_the_same_rules_and_say_stated_confidence():
    ind = make_indication()
    buyer = make_buyer(1, crm_notes="10/02/26 Will take Lambda only below $35/sh.")
    reply = {"SF-ACC-001": {"price_fit": {"option": "out_of_range", "confidence": "high",
                                          "quote": "only below $35/sh"}}}
    merged, _ = rr.merge({"SF-ACC-001": strong()}, reply, {"SF-ACC-001": buyer.crm_notes})
    e = evaluate_buyer(ind, buyer, merged["SF-ACC-001"], CFG)
    assert e.status == "not_a_fit"
    assert e.reasons == ["Price is out of the buyer's range (the reader's stated confidence: high)"]
    assert "probability" not in e.reasons[0]
    # A low stated confidence is a doubt like any other: the rules can ask about it.
    low = {"SF-ACC-001": {"price_fit": {"option": "in_range", "confidence": "low", "quote": "only below $35/sh"}}}
    merged, _ = rr.merge({"SF-ACC-001": strong()}, low, {"SF-ACC-001": buyer.crm_notes})
    assert merged["SF-ACC-001"]["price_fit"].confidence == pytest.approx(0.55)
    # The reader's extra fields are absent from a stage-one answer's dump, so a run with the reader off is unchanged.
    assert set(strong()["price_fit"].model_dump()) == {"value", "probabilities", "confidence"}
