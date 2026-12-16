# How giveaways are drawn, and how to check one

The draw is *commit and reveal*: the bot commits to its randomness before anyone can enter, and reveals it afterwards.

1. **Creating.** The bot picks a random 256-bit `seed` and posts only its SHA-256 hash in the giveaway message
   (*draw seal*). From then on the seed cannot be changed without the hash giving it away.
2. **Entering.** Members enter and leave with the button. The creator cannot enter.
3. **Drawing.** Every entrant gets a ticket, `HMAC-SHA256(key = seed, message = user ID)`. The lowest tickets win.
   People who have left the server by then are skipped and marked as such.
4. **Rerolling.** The prize goes to the next in the same order. Nothing is drawn again, so staff cannot reroll until a
   friend comes up.
5. **Revealing.** `/giveaway audit` gives any member a file with the seed, the entrants, their order and the results.

## Check it yourself

Save the file from `/giveaway audit`, copy the seed, and compare the seal with the one in the original message:

```python
import hashlib, hmac

seed = "..."
entrants = [111, 222, 333]  # user IDs from the file

print(hashlib.sha256(seed.encode()).hexdigest())  # must equal the seal
print(sorted(entrants, key=lambda u: hmac.new(seed.encode(), str(u).encode(), "sha256").hexdigest()))
```

The order must match the file.

## What this does not prove

* Whoever operates the database can read the seed while a giveaway is running. With it they could work out which account
  would win and enter with that one. The method proves that nothing changed after the giveaway started and that staff
  using Discord commands cannot influence it. It cannot protect against the person running the server.
* Someone who deletes their data with `/privacy delete` disappears from the list too. The *entrants hash* recorded at the
  draw then no longer matches, which shows that the list was complete before.
