# Job search definitions

Use these exact rules when a question uses one of these words.

- **active**: status is not 'rejected' and not 'offer'.
- **stale**: active, and last_contact_on is more than 14 days before today. If last_contact_on is empty, use applied_on.
- **overdue**: active, and next_step_due is before today.
- **due this week**: next_step_due is between today and 7 days from today, inclusive.
- **waiting to hear back**: status is 'applied'.