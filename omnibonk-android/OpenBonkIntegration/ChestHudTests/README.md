Against the local prepared, patched Unity workspace:

    python3 make_fixture.py ~/openbonk-build/steam/build/workspace
    dotnet run --project Checks.csproj -c Release

Uses actual generated native wrapper bodies with managed stubs. Do not commit generated copies of private game sources.
