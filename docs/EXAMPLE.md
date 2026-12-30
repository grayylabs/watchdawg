# A real report

This is what Watchdawg wrote about a small shop, word for word. The shop was made for a trial: a change of 57 lines added refunds, and four faults were built into it. The model was Claude Sonnet 5.6. The whole run took two and a half minutes: one helper read the change, the agent checked its list and repaired what was wrong, and a second helper attacked the repairs.

Look at "Repairs" near the end: the second helper found two more things in the repairs, and they were put right as well.

---

# Review of branch change (refunds in parts and for the support desk)
Version uncommitted repairs on 396211d3d0, code ecb8ff8c, compared with 056bc01046. 57 changed lines reviewed, 1 reader. Line numbers are those of 396211d3d0.
**2 blockers, 2 should fix, 6 minor.** All blockers and should-fix are repaired; the minor ones below are open.

### 1 · blocker · fixed · shop/refunds.py:15 · An order can be paid back more than once
Case: ann refunds 12.50 on her 12.50 order twice and gets 25.00. The support desk lists an order twice, resends a batch, or refunds one that was already refunded in part, and the full amount is paid again.
Cause: the limit compares only this amount with the price and ignores order["refunded"]; refund_many (shop/api.py:31) always asks for the full price.
Shown: ran: two calls gave payouts 1250, 1250; ["o1","o1"] gave 1250, 1250; 5.00 then a batch gave 500, 1250.
Repair: limit to cents - refunded; the batch pays what is left and passes over orders with nothing left.
Now: never more than what is left is paid, and an id listed twice counts once. Shown by the proof script (one payout of 1250; 500 then 750) and test_never_more_than_was_paid.

### 2 · blocker · fixed · shop/api.py:13 · Anybody can refund any order and receives the money
Case: bob refunds ann's order and 12.50 goes to bob. An admin refunding one order is paid the customer's money. Error answers also tell a stranger that the order exists.
Cause: refund_order has no owner check and pays user["id"] (shop/api.py:18).
Shown: ran: payouts [("bob", 1250)] and [("sue", 500)].
Repair: the same owner-or-admin rule as show_order, and pay order["owner"].
Now: a stranger gets 404 and nothing is paid; an admin's refund goes to the owner. test_money_goes_to_the_owner_only.

### 3 · should fix · fixed · shop/api.py:28 · One bad order in a batch crashes it after money has gone out
Case: the desk sends a batch with an unknown id or an order older than 30 days. Earlier orders are paid, later ones are not, and there is no answer saying which.
Cause: the loop lets TypeError (order is None) and ValueError ("too late", zero amount) escape.
Shown: ran: TypeError and ValueError('too late'), each with 1250 already paid out.
Repair: pass over orders that can't be refunded and name them in the answer.
Now: the batch goes on, and `skipped` lists unknown, too old and already refunded orders. A request with a list or object as an id is rejected with an error before anything is paid. test_batch_goes_past_orders_it_cannot_refund; ran for the malformed id.

### 4 · should fix · fixed · shop/refunds.py:14 · Refunds come out one cent short
Case: a refund of 0.29 pays 0.28; a support desk refund of a whole 0.57 order pays 0.56.
Cause: int(euros * 100) cuts off the float error instead of rounding.
Shown: ran: payouts 28 and 56.
Repair: round(euros * 100).
Now: 0.29 pays 29 cents and 0.57 pays 57. An amount with more than two decimals is now rounded to the nearest cent instead of cut (5.009 pays 5.01), still never above what is left. test_to_the_cent.

## Minor
- shop/refunds.py:10: 0.001 passes the check, pays out 0 cents and answers 200. (ran)
- shop/refunds.py:14: an amount with more than two decimals is accepted and rounded to a cent instead of refused. (traced)
- shop/refunds.py:10: an amount of "5", None or infinity raises an uncaught error; nothing is paid. (ran)
- shop/refunds.py:14: NaN is refused with Python's own error text. (ran)
- shop/refunds.py:10: True as the amount pays 1.00. (ran)
- shop/refunds.py:15: after a part refund, asking for more than is left answers "more than was paid" without saying what is left. (ran)

## Suggestions
- shop/api.py:28: give a reason with each skipped order, so the desk can tell an expired order from one already refunded or a mistyped id.

## Open questions
- Can two requests for one order run at the same time? The check, the payout and the record are not locked, and the record is written only after the payout. There is no server or database in the repository to tell.
- The support desk is held to the 30 days like owners, as the README reads. Should it be?

## Dropped
- `now` is never passed, and `now=0` would be ignored: no caller passes it, so nothing goes wrong.
- The tests cover one happy path only: not a fault of its own; tests are added with the repairs.

## Repairs
One attack by a fresh helper. It found one fault that the repairs brought (an id listed twice showed as paid and as skipped) and one gap in repair 3 (a malformed id still crashed mid-batch). Both were repaired with one line in refund_many; those last lines were read and run by the repairer only, not attacked again. 6 tests pass. Nothing is committed.

## Not covered
- No web server is in the repository, so what types it passes, how it treats uncaught errors and whether requests run in parallel were not tested.
- What happens if a real `pay_out` fails: the one in the repository cannot.
