# Prompt: referral request

---
Write a LinkedIn referral request from the candidate (facts: `profile/facts.md`) to {{person name (headline)}} at {{company}} about the {{role}} role ({{job link}}).

Return JSON only:
{
  "note": "connection request note, 300 characters or fewer: who the candidate is, the role, asks if they'd be open to a referral or sharing advice",
  "message": "for someone the candidate is already connected to, 90 words or fewer: asks politely for a referral, 1-2 relevant real facts, offers to send the resume, easy to say no to"
}

Style: plain words, no em dashes, no flattery, facts only from `profile/facts.md`.
Output is a DRAFT. The candidate sends it in LinkedIn.
