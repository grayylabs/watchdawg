# Lens: attack the repairs

This change was made to repair faults. Repairs are written in a hurry, by somebody who believes they understand the problem. Assume that one of them is wrong. What a repair breaks hardly ever shows in the repair itself, so read the whole function around it and everything that calls it. Then, for each repair, with the fault it was made for:

1. **Is the cause gone, or only the example?** Try the fault again with other values, another order, another way in.
2. **Is the same fault somewhere else?** The other caller, the sibling function, the copy, the document.
3. **Does it hold in every state** that these lines run in, not only the one that was reported?
4. **Who relied on the old behaviour?** Did a message, a default, an order or a time change on the way?
5. **Was a check made weaker** to let it pass? Do two repairs contradict each other?

Don't report again what was decided or already reported. A repair that is wrong, half done or too broad is a finding.
