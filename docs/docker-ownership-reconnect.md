# Docker vehicle ownership after normal disconnect

The isolated Linux QA service retained one parked vehicle after its synthetic owner left normally. The same enrollment obtained a fresh project-code session, explicitly rebound the original vehicle and retrieved its exact checkpoint. A second authenticated enrollment could read the offline parking record but could neither take the vehicle's identity nor publish a descriptor for it.

The trial used a fresh Black River QA world, two synthetic enrollments, short-lived private invitations and a generated CK1500 descriptor. It ran through the project HTTPS APIs. No personal saves, retail clients or production resources participated.

| Operation | Observed result |
|---|---|
| Owner binds and parks | Registration assigned a vehicle ID. The service accepted checkpoint revision 1 and a descriptor matching that checkpoint. The observer's catalog reported the owner online. |
| Owner leaves | The explicit session-leave request succeeded. A subsequent checkpoint read using the old grant returned HTTP 401. |
| Observer reads offline state | Before the observer opened its own gameplay grant, its catalog contained exactly one parked vehicle with the same owner, vehicle ID, native identity, revision and descriptor. Its subsequent persistent-world lookup returned the submitted position and orientation, attributed to the client checkpoint. |
| Observer attempts ownership | Registering the owner's native vehicle identity returned HTTP 409. Publishing to the owner's vehicle returned HTTP 403. The observer's personal vehicle list remained empty. |
| Owner returns | The service issued a different session grant under the same enrollment. Explicit registration returned the original vehicle ID, revision 1 and the original checkpoint. The catalog again reported the owner online. |
| Both leave | Both gameplay grants were closed normally. A catalog read returned the identical offline parking record. |

Normal leave ended the grant while preserving the enrollment. The test used neither enrollment revocation nor heartbeat expiry. It ran on one service boot and did not measure restart recovery. The position and orientation came from the synthetic checkpoint. Game-side creation, continuous driver control, visible movement and the physical identity of a rendered truck require retail evidence. [World API](../server/world_api.py) · [Parking descriptor handling](../server/campaign_descriptors.py) · [API regression coverage](../tests/test_world_api.py)
