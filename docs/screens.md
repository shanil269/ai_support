# Screen sketches

Text wireframes for the sample UI. Labels in `[brackets]` are keys in
`data/ui/copy.json`; the real text and its Japanese version live there. These are
layout sketches, not a visual design: colour, type, and spacing come later with
`DESIGN.md`.

## Desktop (1280 px and wider)

```
+--------------------------------------------------------------------------+
| [app_name]                       ( [mode_sample_badge] )   [language_toggle] |
+--------------------------------------------------------------------------+
| [intro]                                         [try_live_link]          |
|                                                                          |
| [scenarios_heading]                                                      |
| +--------------------+ +--------------------+ +--------------------+      |
| | Damaged order      | | Shipping cost      | | Change address     |      |
| +--------------------+ +--------------------+ +--------------------+      |
+----------------------------------------------+---------------------------+
| Conversation                                 | [sources_heading]         |
|                                              | +-----------------------+ |
|  visitor: My order arrived damaged.          | | (Policy found)        | |
|                                              | | Damaged, faulty, or   | |
|  assistant: Short answer with a source       | | wrong items           | |
|  reference [1].                              | | excerpt ...  Open ->  | |
|                                              | +-----------------------+ |
|  [typing_indicator]                          |                           |
|                                              | [order_heading]           |
|                                              | [order_id_label]   [____] |
|                                              | [verification_code_label] |
|                                              |                    [____] |
|                                              | ( [order_lookup_button] ) |
+----------------------------------------------+---------------------------+
| [ input_placeholder ................................. ] ( [send_button] ) |
| [sample_input_disabled]  (sample mode only, replaces the input)           |
+--------------------------------------------------------------------------+
| [footer_fictional_notice]  [footer_limits]  About this project  [reset_button] |
+--------------------------------------------------------------------------+
```

- The side panel holds sources and the order form. It is a landmark (`aside`)
  with its own heading.
- Error and limit messages appear as an assistant-style notice in the
  conversation, announced through a polite live region. Form errors appear under
  the field they belong to.

## Mobile (360–767 px)

```
+------------------------------+
| [app_name]   [language_toggle] |
| ( [mode_sample_badge] )      |
+------------------------------+
| [intro]                      |
| [scenarios_heading]          |
| < Damaged | Shipping | Addr >|  (horizontal scroll, all reachable by keyboard)
+------------------------------+
| visitor: My order arrived... |
| assistant: Short answer [1]  |
|   ( Sources (1) v )          |  -> opens the source drawer
|   ( Order details v )        |  -> opens the order section inline
+------------------------------+
| [ input ............ ] (Send)|
+------------------------------+
| footer notices, About, reset |
+------------------------------+
```

## Source drawer (mobile)

```
+------------------------------+
| [sources_heading]      ( X ) |
|------------------------------|
| (Policy found)               |
| Damaged, faulty, or wrong    |
| items                        |
| Full passage text ...        |
|                              |
| (Needs support review)       |
| ...                          |
+------------------------------+
```

- Opens from the bottom as a modal dialog: focus moves to its heading, Tab stays
  inside, Escape and the close button close it, and focus returns to the button
  that opened it.
- No percentage confidence. Only the two evidence labels.

## Invite-code dialog

```
+------------------------------------------+
| [invite_dialog_title]                    |
| [invite_dialog_body]                     |
|                                          |
| [invite_code_label]                      |
| [______________________]                 |
| error text appears here                  |
| [invite_help]                            |
| [live_privacy_notice]                    |
|                                          |
| ( [invite_cancel] )   ( [invite_submit] )|
+------------------------------------------+
```

- A small modal, not a login page. The code field has no autocomplete and is
  never echoed back in an error.
- Errors under the field: `error_invite_invalid`, `error_invite_expired`,
  `error_invite_revoked`, `error_invite_attempts`, `error_live_disabled`.
- On success the dialog closes and the badge changes to `mode_live_badge`.

## Ticket preview and receipt

```
+--------------------------------------------+
| [ticket_heading]                           |
| [ticket_edit_hint]                         |
|                                            |
| Order: YZ-24003                            |
| Topic: Damaged item                        |
| Summary (editable)                         |
| +----------------------------------------+ |
| | The pen case arrived cracked ...       | |
| +----------------------------------------+ |
| [retention_notice]                         |
|                                            |
| ( Cancel )  ( [ticket_confirm_button] )    |
+--------------------------------------------+

after confirm:

+--------------------------------------------+
| (check) [ticket_receipt]                   |
| Demo ticket ID: DEMO-XXXX                  |
| ( [reset_button] )                         |
+--------------------------------------------+
```

- The preview appears only when the visitor asks for a ticket. The assistant
  never promises a refund or replacement.
- The confirm button is disabled while the request is in flight (no double
  submit). `error_ticket_conflict` and `error_stale_confirmation` appear above
  the buttons and offer to reload the draft.

## Error and limit states

Every state from the plan's error list, where it appears, and what the visitor
can do next. Limit messages name the limit that was reached.

| State | Key | Where | Next action |
| --- | --- | --- | --- |
| Empty input | `error_input_empty` | under input | type a question |
| Too-long input (over 800 characters) | `error_input_too_long` | under input, with counter | shorten |
| Unsupported request | `error_unsupported` | conversation | offer a ticket |
| No matching source | `error_no_source` | conversation, panel shows "Needs support review" | offer a ticket |
| Invalid order code | `error_order_not_found` | under order form | retry |
| Invalid invite code | `error_invite_invalid` | invite dialog | retry or stay in sample |
| Expired invite code | `error_invite_expired` | invite dialog | ask for a new code |
| Revoked invite code | `error_invite_revoked` | invite dialog | stay in sample |
| Too many invite attempts | `error_invite_attempts` | invite dialog, submit disabled | wait |
| Live mode disabled | `error_live_disabled` | invite dialog or conversation | back to sample mode |
| Provider timeout | `error_timeout` | conversation | retry |
| Provider refusal or cut-off answer | `error_provider_failure` | conversation | retry or ticket |
| Malformed AI response | `error_malformed_response` | conversation | retry or ticket |
| Ticket conflict | `error_ticket_conflict` | ticket preview | reload draft |
| Stale confirmation | `error_stale_confirmation` | ticket preview | reload draft |
| Expired or ended session | `error_session_ended` | conversation, badge returns to sample | new invite or sample |
| Rate limit | `error_rate_limit` | conversation, send disabled briefly | wait |
| Session turn limit | `limit_session_turns` | conversation, input disabled | start over |
| Per-invite daily limit | `limit_invite_daily` | conversation, input disabled | come back tomorrow (JST) |
| Global daily limit | `limit_global_daily` | conversation, input disabled | sample mode |
| Monthly turn limit | `limit_monthly_turns` | conversation, input disabled | sample mode |
| Monthly budget | `limit_monthly_budget` | conversation, input disabled | sample mode |

When a limit or a disabled live mode stops live AI, the sample scenarios stay
usable, so the visitor is never left on a dead screen.
