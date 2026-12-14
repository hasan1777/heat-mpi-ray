# MPI vs Ray

Same problem (1024x1024, 500 steps), same machine, same session. Median of 3 runs, in seconds.

| workers | MPI | Ray | Ray / MPI |
|---|---|---|---|
| 1 | 6.422 | 8.027 | 1.25x slower |
| 2 | 6.146 | 6.712 | 1.09x slower |
| 4 | 4.014 | 5.788 | 1.44x slower |
| 8 | 4.135 | 6.945 | 1.68x slower |

(Ray was measured with 1, 2, 4 and 8 workers; 6 was not measured.)

## Findings
- MPI was faster than Ray at every worker count we measured.
- Ray's best time was 5.788 s at 4 workers; with 8 workers it got slower again (6.945 s).
- The gap grows with more workers (1.09x at 2 workers, 1.68x at 8).

## Likely reasons (not measured separately)
- In Ray every step goes through the driver: it asks each actor for its edge rows, passes them as object references, and waits for all actors. In MPI the ranks swap halo rows directly with `Sendrecv`, with no central driver.
- Each Ray call has scheduling and serialization overhead; it is paid once per actor per step.

## What Ray gives instead
Ray handles actor creation, scheduling and failures for us, and the code is shorter and easier to write than the MPI version. Whether Ray survives a killed worker was not tested by us here.

## Both versions are correct
Both give exactly the serial result: `max |serial - distributed| = 0.000e+00` (checked by `tests/test_correctness.py` and `tests/test_ray.py`).
