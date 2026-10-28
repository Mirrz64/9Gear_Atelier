# 004: Buying credits with Stripe and Paystack

Status: Accepted
Date: 2026-10-28

## Decision
Users buy credit packs. Stripe takes payment in pounds (card, Apple Pay, Google Pay) and Paystack
takes payment in naira (card, bank transfer, USSD). Prices live on the server, per pack and per
currency, and can be changed with `ATELIER_PACKS` without a code change.

## Why
- Beta users are in both the UK and Nigeria. Paystack supports how Nigerians actually pay
  (transfer, USSD, local cards); Stripe covers the UK and international cards.
- Hosted checkout pages mean card details never touch our servers.

## How payments are trusted
- The browser only says which pack and provider; the server sets the price.
- Credits are added only when the provider confirms payment: when the buyer returns
  (the server asks the provider directly) or through a signed webhook, whichever comes first.
- `fulfil_order` adds an order's credits once, in a locked transaction, and only if the amount
  and currency paid match the order. A "failed" guess (cancelled page) is still honoured if a real
  payment is confirmed later; a mismatch never is.
- Webhooks are rejected unless their signature is valid (and, for Stripe, recent).

## Later
- Subscriptions (monthly credits) once usage patterns are known.
- USD and EUR through Stripe if international demand appears.
