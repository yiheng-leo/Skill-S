"""Namespace the unmodified native SkillOpt adapter's training and optimizer calls."""
import re

import fair_shared as shared

CASES, FAMILIES = shared.CASES, shared.FAMILIES
COHORTS = {301: (301, 302, 303), 401: (401, 402, 403)}
COMMON = 'fair-neutral-common'
NATIVE = 'fair-neutral-native'


def cache_tag(tag):
    """Translate the adapter's logical name before any cache or evaluator lock lookup."""
    prefix, seed, suffix = tag.split('/', 2)
    if not any(seed == str(s) for group in COHORTS.values() for s in group):
        raise ValueError(f'Not a neutral study seed: {seed}')
    if prefix == 'fair-common' and re.fullmatch(r'initial/[012]', suffix):
        return f'{COMMON}/{seed}/{suffix}'
    step = r'(?:fast-[1-8]|slow-[1-4])'
    if prefix == 'fair-skillopt' and re.fullmatch(
            rf'chain-[012]/(?:{step}|optimizer/{step}/[a-zA-Z0-9_-]+)', suffix):
        return f'{NATIVE}/{seed}/{suffix}'
    raise ValueError(f'Unexpected native training tag: {tag}')


def evaluate(tag, skill, mode='sequential'):
    physical = cache_tag(tag)
    record = shared.evaluate(physical, skill, mode=mode)
    if record['tag'] != physical or record['skill'] != skill or record['mode'] != mode:
        raise ValueError(f'Mismatched evaluator record: {physical}')
    # The upstream adapter checks equality with its logical input. Leave the
    # record on disk untouched, including its signature over the physical name.
    return dict(record, tag=tag, cache_tag=physical)


def llm(tag, *args, **kwargs):
    return shared.llm(cache_tag(tag), *args, **kwargs)
