# Labyrinth seal study inputs

Prepare one local compressor labyrinth case for engineering review. The Python
3.11+ reader uses only the standard library. It emits JSON with converted units
and explicit model blockers. It computes no leakage.

From this skill folder, with the package available, try

```sh
python -m labyrinth_seal_study examples/synthetic.xml --reference-bara 1.01325
```

Exit 0 means the case passed input checks. Exit 1 returns a case with unsupported
model choices. Exit 2 signals unreadable or invalid input. Keep the resulting
case data private. See [SKILL.md](SKILL.md) for the Java workflow and checks.

From the community skills repository root, run the tests with

```sh
uv run pytest skills/process/neqsim-labyrinth-seal-study/tests
```
