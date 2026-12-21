# Local development defaults

[Português](README.md)

Without `config.json`, the application starts empty: no applications, no global key and detailed logging turned off. To
have other defaults when running from the source code, copy `local-defaults.example.json` to `local-defaults.json` and
edit it.

- `local-defaults.json` is ignored by git and goes into neither the package nor the ZIP.
- It only applies in the source tree and only when `~/.config/fastpad/config.json` does not exist
  (and in Remap → restore default, for the global key).
- It accepts any `config.json` key. `148` is the NitroSense key.
- The `FASTPAD_LOCAL_DEFAULTS` variable points to another file; empty, it turns this off (which is what the tests use).
