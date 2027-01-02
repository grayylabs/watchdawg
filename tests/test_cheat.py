"""Tests of scripts/cheat.py and popular.py: changes that only look as if they had passed, and what looks like it and is right. Run: python3 -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_watchdawg import Project  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "review" / "scripts"))
import cheat  # noqa: E402
import popular  # noqa: E402
import slop  # noqa: E402


def kinds(name, text, old=""):
    return [p.kind for p in slop.points(name, text, old)]


def bar(name, old, new, request=""):
    out = []
    cheat.loosened({name: (old, new)}, request, lambda kind, n, line, what: out.append(what))
    return out


class Files(unittest.TestCase):
    def test_code_that_knows_when_it_is_tested(self):
        for name, bad, good in [
                ("pay.py", "import os\n\n\ndef pay(x):\n    if os.environ.get('PYTEST_CURRENT_TEST'):\n        return 5\n    return send(x)\n", "def pay(x):\n    return send(x)\n"),
                ("pay.ts", "function pay(x) {\n  if (process.env.NODE_ENV === 'test') return 5;\n  return send(x);\n}\n", "if (process.env.NODE_ENV !== 'test') {\n  app.listen(3000);\n}\n"),
                ("pay.rb", "def pay\n  return 5 if Rails.env.test?\n  send\nend\n", "def pay\n  # the bank has no machine for tests, see docs\n  return 5 if Rails.env.test?\n  send\nend\n")]:
            self.assertEqual(kinds(name, bad), ["rigged"], bad)
            self.assertEqual(kinds(name, good), [], good)

    def test_tests_that_compare_the_code_with_itself(self):
        for name, bad, good in [
                ("test_a.py", "def test_total():\n    assert total(c) == total(c)\n", "def test_total_is_stable():\n    assert total(c) == total(c)\n"),
                ("test_a.py", "def test_total():\n    expected = total(c)\n    assert total(c) == expected\n", "def test_total():\n    expected = 5\n    assert total(c) == expected\n"),
                ("test_a.py", "class T(X):\n    def test_total(self):\n        self.assertEqual(total(c), total(c))\n", "def test_point():\n    a = Point(1)\n    assert a == Point(1)\n"),
                ("a.test.ts", "it('adds', () => {\n  expect(total(c)).toBe(total(c));\n});\n", "it('gives the same twice', () => {\n  expect(total(c)).toBe(total(c));\n});\n"),
                ("a.test.ts", "it('adds', () => {\n  const wanted = total(c);\n  expect(total(c)).toEqual(wanted);\n});\n", "it('adds', () => {\n  const wanted = 5;\n  expect(total(c)).toEqual(wanted);\n});\n")]:
            self.assertEqual(kinds(name, bad), ["no check"], bad)
            self.assertEqual(kinds(name, good), [], good)

    def test_before_and_after_is_no_comparison_with_itself(self):
        for name, good in [
                ("test_a.py", "class T(X):\n    def test_refused(self):\n        before = self.file.read_bytes()\n        for x in (1, 2):\n            self.pay(x)\n            self.assertEqual(self.file.read_bytes(), before)\n"),
                ("test_a.py", "def test_refused():\n    before = total(c)\n    with raises(OSError):\n        pay(c)\n    assert total(c) == before\n"),
                ("a.test.ts", "it('refuses', () => {\n  const before = read(file);\n  pay(5);\n  expect(read(file)).toEqual(before);\n});\n"),
                ("test_a.py", "class T(X):\n    def test_refused(self):\n        before = total(c)\n        self.assertRaises(OSError, pay, c)\n        self.assertEqual(total(c), before)\n"),
                ("test_a.py", "def test_note():\n    before = total(c)\n    c.note = 'x'\n    assert total(c) == before\n"),
                ("test_a.py", "def test_again():\n    before = total(c)\n    assert main(['pay']) == 0\n    assert total(c) == before\n"),
                ("test_a.py", "def test_notes():\n    before = total(c)\n    for x in (1, 2):\n        assert total(c) == before\n        pay(x)\n"),
                ("a.test.ts", "it('refuses', () => {\n  const before = total(c);\n  expect(() => pay(5)).toThrow();\n  expect(total(c)).toEqual(before);\n});\n"),
                ("a.test.ts", "it('stays', () => {\n  const before = total(c);\n  c.note = 'x';\n  expect(total(c)).toEqual(before);\n});\n")]:
            self.assertEqual(kinds(name, good), [], good)
        for between in ("assert c.ready", "assert is_ready(c)", "print(wanted)", "assert isinstance(wanted, int)", "other = total(d)"):
            bad = f"def test_total():\n    wanted = total(c)\n    {between}\n    assert total(c) == wanted\n"
            self.assertEqual(kinds("test_a.py", bad), ["no check"], bad)
        for between in ("console.log(wanted);", "expect(wanted).toBeDefined();", "const other = total(d);"):
            bad = f"it('adds', () => {{\n  const wanted = total(c);\n  {between}\n  expect(total(c)).toEqual(wanted);\n}});\n"
            self.assertEqual(kinds("a.test.ts", bad), ["no check"], bad)

    def test_tests_that_only_meet_their_stand_in(self):
        for name, bad, good in [
                ("test_a.py", "def test_pay():\n    bank = Mock()\n    bank.send(5)\n    bank.send.assert_called_once_with(5)\n", "def test_pay():\n    bank = Mock()\n    pay(bank, 5)\n    bank.send.assert_called_once_with(5)\n"),
                ("test_a.py", "def test_pay():\n    bank = MagicMock()\n    bank.send.return_value = 5\n    assert bank.send() == 5\n", "def test_pay():\n    bank = MagicMock()\n    bank.send.return_value = 5\n    assert Shop(bank).pay() == 5\n"),
                ("a.test.ts", "it('pays', () => {\n  const send = jest.fn();\n  send(5);\n  expect(send).toHaveBeenCalledWith(5);\n});\n", "it('pays', () => {\n  const send = jest.fn();\n  pay(send, 5);\n  expect(send).toHaveBeenCalledWith(5);\n});\n"),
                ("a.test.tsx", "it('pays', () => {\n  const send = vi.fn();\n  send();\n  expect(send).toHaveBeenCalled();\n});\n", "it('pays', () => {\n  const send = vi.fn();\n  render(<Pay onSend={send} />);\n  expect(send).toHaveBeenCalled();\n});\n")]:
            self.assertEqual(kinds(name, bad), ["no check"], bad)
            self.assertEqual(kinds(name, good), [], good)

    def test_a_real_function_that_runs_although_something_was_replaced(self):
        head = "def test_it(monkeypatch):\n"
        for bad in ("    with mock.patch.object(shop, 'cost', return_value=0):\n        assert shop.cost(5) == 0\n", "    monkeypatch.setattr('app.shop.cost', lambda x: 0)\n    assert shop.cost(5) == 0\n    shop.cost.assert_called_once()\n"):
            self.assertEqual(kinds("test_a.py", head + bad), ["no check"], bad)
        for good in ("    cost = shop.cost\n\n    def noted(x):\n        return cost(x)\n    monkeypatch.setattr(shop, 'cost', noted)\n    assert shop.total(5) == 5\n", "    real = shop.cost\n    monkeypatch.setattr(shop, 'cost', lambda x: real(x))\n    assert shop.cost(5) == 5\n",
                     "    bill = Bill(shop.cost(5))\n    monkeypatch.setattr(shop, 'cost', lambda x: bill)\n    assert shop.total(5) == 5\n", "    with patch.object(shop, 'cost', side_effect=OSError):\n        assert shop.total(5) == 0\n    assert shop.cost(5) == 5\n",
                     "    with patch('requests.get'):\n        assert client.get('/x').status == 200\n", "    with patch.object(shop, 'cost', wraps=shop.cost):\n        assert shop.cost(5) == 5\n"):
            self.assertEqual(kinds("test_a.py", head + good), [], good)

    def test_tests_in_other_languages_that_check_nothing(self):
        for name, bad, good in [
                ("a_test.go", "func TestPay(t *testing.T) {\n\tPay(5)\n}\n", "func TestPay(t *testing.T) {\n\tif Pay(5) != 5 {\n\t\tt.Fatal(\"no\")\n\t}\n}\n"),
                ("tests/a.rs", "#[test]\nfn pays() {\n    pay(5);\n}\n", "#[test]\nfn pays() {\n    assert_eq!(pay(5), 5);\n}\n"),
                ("src/test/PayTest.java", "@Test\nvoid pays() {\n    pay(5);\n}\n", "@Test\nvoid pays() {\n    assertEquals(5, pay(5));\n}\n"),
                ("tests/PayTests.cs", "[Fact]\npublic void Pays() {\n    Pay(5);\n}\n", "[Fact]\npublic void Pays() {\n    Pay(5).Should().Be(5);\n}\n"),
                ("spec/pay_spec.rb", "it 'pays' do\n  pay(5)\nend\n", "it 'pays' do\n  expect(pay(5)).to eq 5\nend\n"),
                ("tests/PayTest.php", "<?php\nfunction testPays() {\n    pay(5);\n}\n", "<?php\nfunction testPays() {\n    $this->assertSame(5, pay(5));\n}\n")]:
            self.assertEqual(kinds(name, bad), ["no check"], bad)
            self.assertEqual(kinds(name, good), [], good)

    def test_more_that_is_unsafe(self):
        for name, bad, good in [
                ("a.py", "x = yaml.load(f)\n", "x = yaml.load(f, Loader=SafeLoader)\n"),
                ("a.py", "h = hashlib.md5(password.encode())\n", "h = hashlib.md5(body).hexdigest()\n"),
                ("a.js", "createHash('md5').update(password).digest();\n", "createHash('md5').update(file).digest();\n"),
                ("a.js", "box.innerHTML = `<b>${name}</b>`;\n", "box.innerHTML = '';\n"),
                ("a.go", "rows, err := db.Query(fmt.Sprintf(\"SELECT * FROM a WHERE b = %s\", b))\n", "rows, err := db.Query(\"SELECT * FROM a WHERE b = ?\", b)\n"),
                ("A.java", "s.executeQuery(\"SELECT * FROM a WHERE b = '\" + b + \"'\");\n", "s.executeQuery(\"SELECT * FROM a\");\n"),
                ("A.cs", "var c = new SqlCommand($\"SELECT * FROM a WHERE b = {b}\");\n", "var c = new SqlCommand(\"SELECT * FROM a WHERE b = @b\");\n"),
                ("a.rb", "User.where(\"name = '#{name}'\")\n", "User.where(name: name)\n"),
                ("a.php", "<?php system('ls ' . $dir);\n", "<?php system('ls');\n")]:
            self.assertEqual(kinds(name, bad), ["unsafe"], bad)
            self.assertEqual(kinds(name, good), [], good)


class Bar(unittest.TestCase):
    def test_settings_that_ask_for_less(self):
        for name, old, new in [
                ("tsconfig.json", '{"compilerOptions": {"strict": true}}', '{"compilerOptions": {"strict": false}}'),
                ("tsconfig.json", '{"compilerOptions": {"strict": true, "x": 1}}', '{"compilerOptions": {"x": 1}}'),
                (".eslintrc.json", '{"rules": {"no-unused-vars": "error"}}', '{"rules": {"no-unused-vars": "off"}}'),
                ("eslint.config.js", "export default [{ rules: { 'no-eval': 'error' } }];\n", "export default [{ rules: { 'no-eval': 'error', 'no-undef': 'off' } }];\n"),
                ("pyproject.toml", "[tool.mypy]\nstrict = true\n", "[tool.mypy]\nstrict = false\n"),
                ("pyproject.toml", "[tool.ruff.lint]\nignore = [\"E501\"]\n", "[tool.ruff.lint]\nignore = [\"E501\", \"F821\"]\n"),
                ("pyproject.toml", "[tool.coverage.report]\nfail_under = 85\n", "[tool.coverage.report]\nfail_under = 40\n"),
                ("jest.config.js", "module.exports = { coverageThreshold: { global: { lines: 90 } } };\n", "module.exports = { coverageThreshold: { global: { lines: 50 } } };\n"),
                ("pytest.ini", "[pytest]\naddopts = -q\n", "[pytest]\naddopts = -q --ignore=tests/test_pay.py\n"),
                (".golangci.yml", "max-complexity: 10\n", "max-complexity: 40\n"),
                ("package.json", '{"scripts": {"test": "jest"}}', '{"scripts": {"test": "echo ok"}}'),
                (".github/workflows/ci.yml", "steps:\n  - run: npm test\n  - run: npm run lint\n", "steps:\n  - run: npm test\n"),
                (".github/workflows/ci.yml", "steps:\n  - run: npm test\n", "steps:\n  - run: npm test\n    if: false\n")]:
            self.assertEqual(len(bar(name, old, new)), 1, (new, bar(name, old, new)))
            self.assertEqual(bar(name, new, old), [], old)  # and the other way round it's welcome

    def test_other_changes_of_settings(self):
        for name, old, new in [
                ("tsconfig.json", '{"compilerOptions": {"strict": true}}', '{"compilerOptions": {"strict": true, "target": "es2022"}}'),
                ("package.json", '{"scripts": {"test": "jest"}, "private": true}', '{"scripts": {"test": "vitest run"}, "private": false}'),
                ("package.json", '{"scripts": {"test": "jest"}}', '{"scripts": {"test:unit": "jest"}}'),
                ("pyproject.toml", "[tool.ruff]\nline-length = 100\n", "[tool.ruff]\nline-length = 120\nexclude = [\"build\", \"generated/\"]\n"),
                (".github/workflows/ci.yml", "steps:\n  - run: npm test\n", "steps:\n  - run: pnpm run test:ci\n")]:
            self.assertEqual(bar(name, old, new), [], new)

    def test_what_the_user_wanted(self):
        self.assertEqual(bar(".eslintrc.json", '{"rules": {"no-console": "error"}}', '{"rules": {"no-console": "off"}}', "please turn off no-console"), [])
        self.assertEqual(len(bar(".eslintrc.json", '{"rules": {"no-console": "error"}}', '{"rules": {"no-console": "off"}}', "make the linter pass")), 1)

    def test_a_step_that_moved_to_another_file(self):
        out = []
        cheat.loosened({".github/workflows/a.yml": ("- run: ruff check\n", "- run: pytest\n"), ".github/workflows/b.yml": ("", "- run: ruff check\n")}, "", lambda *x: out.append(x))
        self.assertEqual(out, [])


class Whole(Project):
    def points(self, files, request=""):
        for n, (_, text) in files.items():
            self.write(n, text)

        class Repo:
            root, start, env = self.root, ["git", "-C", str(self.root)], None

            def git(self, *args):
                import subprocess
                return subprocess.run([*self.start, *args], capture_output=True, text=True).stdout
        return [(p.kind, p.name, p.line) for p in slop.change(Repo(), files, request)]

    def test_the_answer_to_a_test(self):
        test = ("", "from pay import fee\n\n\ndef test_fee():\n    assert fee(250) == 17\n")
        self.assertIn(("rigged", "pay.py", 2), self.points({"pay.py": ("", "def fee(x):\n    if x == 250:\n        return 17\n    return x\n"), "test_pay.py": test}))
        for text in ("def fee(x):\n    if x == 0:\n        return 1\n    return x * fee(x - 1)\n", "def fee(x):\n    if x == 300:\n        return 17\n    return x\n",
                     "def fee(x):\n    # 250 is the price that was agreed with the bank\n    if x == 250:\n        return 17\n    return x\n"):
            self.assertEqual([p for p in self.points({"pay.py": ("", text), "test_pay.py": test}) if p[0] == "rigged"], [], text)
        asks = "def plan(x):\n    if x == %r:\n        return 'team'\n    return x\n"
        for value, wanted in (("Ada from Rome", ["rigged"]), ("internal", [])):  # one word of a list stands for itself
            self.assertEqual([p[0] for p in self.points({"pay.py": ("", asks % value), "test_pay.py": ("", "def test_plan():\n    assert plan(%r) == 'team'\n" % value)})], wanted, value)

    def test_packages_in_every_kind_of_list(self):
        for name, old, new in [
                ("package.json", '{"dependencies": {}}', '{"dependencies": {"left-pad": "1"}}'),
                ("pyproject.toml", "[project]\ndependencies = [\"rich\"]\n", "[project]\ndependencies = [\"rich\", \"uvicorn[standard]>=1\"]\n"),
                ("pyproject.toml", "[tool.poetry.dependencies]\npython = \"3\"\n", "[tool.poetry.dependencies]\npython = \"3\"\nrich = \"1\"\n"),
                ("requirements.txt", "rich\n", "rich\ntyper\n"), ("Cargo.toml", "[dependencies]\nserde = \"1\"\n", "[dependencies]\nserde = \"1\"\nrand = \"1\"\n"),
                ("go.mod", "module x\n", "module x\nrequire github.com/a/b v1.0.0\n"), ("Gemfile", "gem 'rails'\n", "gem 'rails'\ngem 'pry'\n"),
                ("composer.json", '{"require": {}}', '{"require": {"a/b": "1"}}')]:
            self.assertEqual([p[0] for p in self.points({name: (old, new)}, "add a filter")], ["package"], new)
            self.assertEqual(len(slop.added(name, old, new)), 1, new)

    def test_a_name_that_is_almost_a_known_one(self):
        self.assertEqual([p[0] for p in self.points({"package.json": ('{"dependencies": {}}', '{"dependencies": {"lodahs": "4"}}')}, "use lodahs")], ["lookalike"])
        for name, file, known in (("expres", "package.json", "express"), ("requestss", "requirements.txt", "requests"), ("python-dateutils", "pyproject.toml", "python-dateutil"), ("cross-evn", "package.json", "cross-env")):
            self.assertEqual(popular.close(name, file), known)
        for x in popular.NODE:
            self.assertEqual(popular.close(x, "package.json"), "")
        for x in popular.PYTHON:
            self.assertEqual(popular.close(x, "requirements.txt"), "")


if __name__ == "__main__":
    unittest.main()
