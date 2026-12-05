<!-- Read `.meshkore/context/principles.md`, «Fix the class, never the case», before opening this. The line between
     design and patch is WHERE the knowledge lives and WHO reads it. -->

## Class

<!-- The class of failure this fixes, not the case that showed it: which piece produced it, and why every case of
     the class gets better with this change. -->

## Varied

<!-- The variant you tested that the recorded case did not have: another word, another language, another domain. -->

## The three tests

- [ ] **One word.** Change one word of the request (hotel→restaurant, Seville→Los Angeles, ES→EN): the fix still holds.
- [ ] **New piece.** Add a new piece of the same kind (a widget, a connector, an action): it works by declaring its
      own, without touching this code.
- [ ] **Owner.** The knowledge lives in its owner, declared once (a manifest, a playbook of a type of task, a
      language pack) and a general mechanism reads it. Nothing here decides by the user's words where an id or a
      verdict exists, and no text reacts to a recorded sentence.

## Not verified

<!-- What was not measured: not run live, not tried with the real model, a path no test reaches. «Nothing» is an
     answer only when it is true. -->
