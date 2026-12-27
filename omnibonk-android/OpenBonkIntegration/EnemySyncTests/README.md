Run against a locally prepared, OB34-patched Unity workspace:

    python3 make_fixture.py ~/openbonk-build/steam/build/workspace
    dotnet run --project Checks.csproj -c Release

The fixture extracts actual generated wrapper methods and interpolation sources into this test folder and executes them with small managed Unity stubs. It is not a Unity/player test. Do not commit generated copies of private game sources.
