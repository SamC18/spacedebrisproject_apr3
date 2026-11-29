# Test-satellite selection rules (write once, then do not change)

Purpose: the v1 decay model was tuned on four satellites. These rules decide
which other satellites count as an independent test, so the list cannot be
picked after seeing which ones the model gets right.

1. **Natural decay only.** No thruster burn, reboost, or orbit lowering after
   the start date. Satellites with such burns are used only from after the
   last burn, or not at all.
2. **Start altitude from orbit history.** Use the satellite's own historical
   orbit data (TLEs) on a stated start date. Record the date and the source.
3. **Reentry date from an agency or catalog source.** Record the source.
4. **Mass from an agency or operator source.** Record the source.
5. **Area rule fixed in advance.** Tumbling or unknown attitude: total surface
   area / 4 (average cross-section of a convex tumbling body). Stable,
   pointing satellites: projected area from published dimensions. Write down
   which rule was used and the dimensions behind it.
6. **Solar flux rule fixed in advance.** Use the mean F10.7 over the decay
   period from one official archive for every satellite. Record the source.
7. **Spread across altitude bands as far as data allows.** If a band cannot be
   covered with good data, say so in the write-up rather than filling it with
   weak data.
8. **Freeze the list before testing the new model.** Run
   `baseline_decay_test.py --lock` and commit the `.lock` file to Git. After
   that, no satellite is added or removed because of its error.
9. **Exclusions are documented, not silent.** If a satellite is later found to
   be invalid (for example, an undiscovered burn), record it as an exclusion
   with the reason and the date.
10. **Report everything.** Show every satellite's error (signed and absolute),
    including the bad ones, and give the result as a range.
