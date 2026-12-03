# BigBucks

BigBucks is one paper-trading context: a person practices investing with virtual cash, truthful market data, and an append-only account history.

## Language

**Paper portfolio**:
A practice collection of virtual cash and positions owned by one account. It has no real-money value or brokerage effect.
_Avoid_: account balance, wallet

**Order**:
A reviewed instruction to buy or sell a quantity of one security in the **paper portfolio**.
_Avoid_: trade, transaction

**Fill**:
The completed result of an **Order** at its authoritative reference price and time.
_Avoid_: execution, transaction

**Ledger**:
The append-only account history of cash movements and **fills**. This is the canonical user-facing and domain term.
_Avoid_: Activity

**Ledger entry**:
One immutable deposit, buy **fill**, sell **fill**, or adjustment recorded in the **Ledger**.
_Avoid_: activity item, transaction

**Portfolio epoch**:
One continuous generation of the **paper portfolio** beginning at account creation or a reset. Earlier generations remain part of the account history but are outside the current portfolio view.
_Avoid_: reset version, portfolio generation

**Corporate-action freeze**:
A safety state in which an affected position cannot be traded or currently valued because a possible split or reverse split makes its quantity unreliable.
_Avoid_: halted position, locked stock
