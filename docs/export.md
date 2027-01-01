# Include files

```sh
python -m retrochipmap.export MACHINE [NAME[=AS] ...]
```

Without names it writes every constant of the machine's module. `NAME=AS` renames one.

| Option | Effect |
|---|---|
| `--format` | `ca65` (the default), `gas` or `c` |
| `--labels` | Adds the addresses of label sets, separated by commas |
| `--chip CHIP@BASE` | Adds a chip on a cartridge, such as `pokey@0x0450`, as `CHIP_REGISTER` |
| `--prefix` | Goes before each name that is not renamed |
| `--output` | Writes this file |
| `--check` | Fails if `--output` is not what would be written |

Keep the file in the project that uses it, so that building it does not need Python, and run the
same command with `--check` in its tests.
