"""Opt-in, bounded one-shot checks. Stop prevents new submissions."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import islice
from threading import Event

from .checker import check_url, validate_url


_MAX_TARGETS = 100


def check_batch(urls, *, workers=4, timeout=10, stop=None):
    """Yield results as checks finish. In-flight checks finish within their timeout."""
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 8:
        raise ValueError('Workers must be an integer from 1 to 8.')
    if not 0 < timeout <= 60:
        raise ValueError('Timeout must be greater than 0 and at most 60 seconds.')
    # Read one extra target to detect overflow without exhausting the iterable.
    targets = list(islice(urls, _MAX_TARGETS + 1))
    if len(targets) > _MAX_TARGETS:
        raise ValueError(f'At most {_MAX_TARGETS} targets are allowed.')
    for url in targets:
        validate_url(url)
    stop = stop if stop is not None else Event()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        pending = set()
        index = 0
        while pending or index < len(targets):
            while not stop.is_set() and index < len(targets) and len(pending) < workers:
                pending.add(executor.submit(check_url, targets[index], timeout))
                index += 1
            if not pending:
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                yield future.result()
