Run `python3 test_update.py` for the guarded source updater. For the isolated managed pointer test, place the patched pinned OpenBonk `MicrowaveItemButton.cs` (with the existing StartHover hook) in `generated/` and run `dotnet run -c Release`. Unity stubs verify interface dispatch, item selection remains native, and disabled mode is untouched. No Android device render or proprietary game asset is included.

The tooltip uses the lowest actual item-button corner plus a fixed 12-unit gap, cached across hover changes, and grows downward. Prior free-band installations are migrated idempotently.
