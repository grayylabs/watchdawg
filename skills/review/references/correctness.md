# Lens: correctness

Does the change do what it is meant to do, for everybody, in every state?

1. **For each changed function, query, route or component:** who calls it, what do they rely on, and is that still so?
2. **For each path the change touches,** go through the states: nothing, one, many; the same thing twice; two at the same time; stopped halfway; something it needs is slow, refuses or fails; midnight, the end of a month, another time zone; data that the version before wrote.
3. **On both sides of each border:** the same names, units, formats and limits? Are the ends counted in or out? Is rounding done the same way?
4. **For each line that was removed:** who needed it?
5. **For each call into a library or another service:** does it exist in the version that the project uses, and does it answer the way the change expects?
6. **If something is repaired here:** is it the cause, or only the place where it showed?
7. **For each promise,** in the commit message, a document, a written rule of the project or on the screen: is it kept on the failing paths too?
