# Financial calculations

app/commerce/money.py centralizes decimal validation, line rounding and conversion to integer minor units. Supported codes have explicit scales of zero, two or three digits. Input with excess precision is rejected. Computed quote lines and discounts round half up. Invoice totals add validated amounts in decimal arithmetic.

Database columns and parts of the API remain floats. The list of supported calculation currencies does not guarantee a provider accepts each one. Validate actual merchant capabilities before checkout. Financial history migration, subscription billing parity, immutable snapshots, refund reconciliation and credit notes remain open. Typed-name acceptance is not proof of a certified digital signature.
