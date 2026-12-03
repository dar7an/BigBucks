# Raw prices and corporate-action freeze

BigBucks stores raw/as-traded prices because user positions do not model corporate-action adjustments. When a split-like discontinuity is detected in those raw prices, affected positions enter a corporate-action freeze instead of being silently misvalued or traded on unreliable quantities.

## Considered options

- Fully adjusting positions for corporate actions was rejected for this redevelopment because correct handling requires reliable corporate-action data plus cash-in-lieu, fractional-share, dividend, merger, and symbol-change semantics.
- Using adjusted prices without adjusting positions was rejected because it would mix two incompatible valuation bases.
- Freezing only clearly affected positions is conservative and imperfect, but preserves the central invariant that BigBucks must not silently misstate portfolio value or execute orders from unreliable quantities.
