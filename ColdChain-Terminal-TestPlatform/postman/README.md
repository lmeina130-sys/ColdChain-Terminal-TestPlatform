# Postman API collection

1. Start the local server: `PYTHONPATH=src python -m coldchain_testkit.server`.
2. Start a TCP simulator in another terminal: `PYTHONPATH=src python -m coldchain_testkit.simulator --device CC_001 --mode normal`.
3. Import `ColdChain_API.postman_collection.json` into Postman.
4. Run requests in order: Health -> Login -> List devices -> Dashboard -> Device history -> Update threshold -> List alarms -> Acknowledge alarm -> Logout.
5. Login test script stores the returned Bearer Token in the collection environment variable.
6. To test abnormal alarms, start another simulator using `--device CC_002 --mode alarm` and update `deviceId` to `CC_002`.

Default credentials are for local demo only. Do not deploy them publicly.
