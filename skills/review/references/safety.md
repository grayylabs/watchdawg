# Lens: safety and privacy

What could somebody do with this change that they may not do? What could leak, vanish, or run up a bill?

1. **For each way in** (route, handler, job, command, message): where is it established who is asking, and that they may do this to this very object? An id in a request is a claim. If a setting is missing, does it stay shut?
2. **Follow text from outside** to everything powerful it reaches: a query, a shell, a file path, an address that is fetched, HTML, a template, a redirect, a log, the prompt of a model.
3. **For each message from another system:** is the signature checked before anything is done? What if it comes twice, or late?
4. **For each piece of private data:** where is it now stored, sent or logged that it wasn't before? Does deleting reach every copy? Is there a secret in code, a log, an error, or what goes to a browser?
5. **For each thing without a limit:** can one person fill the disk, hold every connection, or spend money without end?
6. **What the project pulls in:** new packages, build workflows, and files that instruct agents (`AGENTS.md`, skills, hooks). Those are code too.

That the code next to it does the same proves nothing: it may be wrong there too.

Name who the attacker or the unlucky person is, what they send, and what they get. "Best practice" without that is not a finding.
