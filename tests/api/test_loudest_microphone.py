import numpy as np

from meetmind.integrations.audio.loudest_microphone import LoudestMicrophone


def chunk(level: int) -> bytes:
    return np.full(1600, level, dtype=np.int16).tobytes()


def test_only_the_microphone_being_spoken_into_is_kept():
    gate = LoudestMicrophone()
    assert gate.keeps("near", chunk(8000), 0.0)
    assert not gate.keeps("far", chunk(1500), 0.05)    # the same voice from across the table
    assert gate.keeps("near", chunk(8000), 0.1)


def test_two_people_talking_about_as_loud_are_both_kept():
    gate = LoudestMicrophone()
    assert gate.keeps("a", chunk(6000), 0.0)
    assert gate.keeps("b", chunk(5000), 0.05)


def test_a_quiet_microphone_is_heard_again_once_the_loud_one_stops():
    gate = LoudestMicrophone()
    gate.keeps("near", chunk(8000), 0.0)
    assert not gate.keeps("far", chunk(1500), 0.1)
    assert gate.keeps("far", chunk(1500), 1.0)
