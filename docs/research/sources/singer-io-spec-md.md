# singer-io-spec-md

- title: Singer specification
- publisher: Singer contributors
- url: https://github.com/singer-io/getting-started/blob/master/docs/SPEC.md
- raw_sha256: 39807d2f15300dbd71eb25824bd0a06d384858a6b4feb7547db1fd014c9a60a3

## Passage 1
- locator: "State"

> A common use case of state is to record the spot in the stream where the last invocation left off. If the Tap is invoked without a `--state STATE` argument, it should start at the beginning of the stream or at some appropriate default position. If it is invoked with a `--state STATE` argument it should read in the state file and start from the corresponding position in the stream.

## Passage 2
- locator: "Example"

> ``` {"type": "SCHEMA", "stream": "users", "key_properties": ["id"], "schema": {"required": ["id"], "type": "object", "properties": {"id": {"type": "integer"}}}} {"type": "RECORD", "stream": "users", "record": {"id": 1, "name": "Chris"}} {"type": "RECORD", "stream": "users", "record": {"id": 2, "name": "Mike"}} {"type": "SCHEMA", "stream": "locations", "key_properties": ["id"], "schema": {"required": ["id"], "type": "object", "properties": {"id": {"type": "integer"}}}} {"type": "RECORD", "stream": "locations", "record": {"id": 1, "name": "Philadelphia"}} {"type": "STATE", "value": {"users": 2, "locations": 1}} ```

## Claim

The Singer spec defines SCHEMA/RECORD/STATE messages, discovery mode, state for incremental resume, andcatalog selection rules every tap must honour.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
