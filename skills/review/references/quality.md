# Lens: code quality and tests

Will the next person understand this, change it safely, and be warned when they break it?

**These are findings, because they hide faults:**

1. **A check that checks less.** For each changed test: which assertion went, got looser or is skipped, and what protects that now? Where an expected value was changed to fit: which of the two is right?
2. **A test that can't fail,** or that only checks its own stand-in. Name a wrong version of the code that would still pass.
3. **A claim that isn't so:** a comment, document or commit message that says something the code doesn't do. A placeholder or a fixed value where the real thing belongs. Something that was asked for and isn't there.
4. **A fault that nobody hears of:** an error that is caught and dropped, or turned into an empty or fixed answer. A warning or a type error that was switched off, not solved.

**These are suggestions,** best first, each with the place, what to do instead, and what gets simpler:

- It exists already, or twice in this very change in other words. Search for the behaviour, not the name.
- It could be less: a layer with one user, an option nobody sets, a case that can't happen, a file or a package that nobody asked for.
- Two places that must agree, and nothing that keeps them together.
- Something nothing uses any more.
- The rest of the project does this another way.

If your version is only different, leave it. Formatting and naming taste are not worth a line.
