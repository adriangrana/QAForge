from concurrent.futures import ThreadPoolExecutor
import socket
import time

import pytest

from qaforge.target_lifecycle import publish_terminal, read_terminal, serve_until_terminal


@pytest.mark.parametrize('reason', ['completed', 'cancelled', 'failed'])
def test_terminal_is_write_once(tmp_path, reason):
    marker = tmp_path / 'terminal'
    assert read_terminal(marker) is None
    publish_terminal(marker, reason)
    assert read_terminal(marker) == reason
    with pytest.raises(FileExistsError):
        publish_terminal(marker, 'completed')
    assert read_terminal(marker) == reason


@pytest.mark.parametrize('value', ['', 'success', None, True])
def test_invalid_terminal_refused(tmp_path, value):
    marker = tmp_path / 'terminal'
    with pytest.raises(ValueError):
        publish_terminal(marker, value)
    assert not marker.exists()


def test_concurrent_terminal_decisions(tmp_path):
    marker = tmp_path / 'terminal'

    def write(reason):
        try:
            publish_terminal(marker, reason)
            return reason
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [v for v in pool.map(write, ('completed', 'cancelled')) if v]
    assert len(winners) == 1 and read_terminal(marker) == winners[0]
    assert list(tmp_path.iterdir()) == [marker]


def test_malformed_and_symlink_marker_refused(tmp_path):
    marker = tmp_path / 'terminal'
    marker.write_bytes(b'completed\n')
    with pytest.raises(ValueError):
        read_terminal(marker)
    marker.unlink()
    other = tmp_path / 'other'
    other.write_bytes(b'completed')
    marker.symlink_to(other)
    with pytest.raises(OSError):
        read_terminal(marker)
    with pytest.raises(FileExistsError):
        publish_terminal(marker, 'failed')
    assert other.read_bytes() == b'completed'


@pytest.mark.parametrize('reason, count', [('completed', 0), ('completed', 3), ('cancelled', 1), ('failed', 0)])
def test_socket_loop_follows_host_not_request_count(tmp_path, reason, count):
    marker, address = tmp_path / 'terminal', str(tmp_path / 'sock')
    handled = []
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(address)
        listener.listen(2)

        def handle(peer):
            handled.append(peer.recv(1))
            peer.sendall(b'x')

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(serve_until_terminal, listener, handle,
                                 deadline=time.monotonic()+4, path=marker)
            for _ in range(count):
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(1)
                    client.connect(address)
                    client.sendall(b'a')
                    assert client.recv(1) == b'x'
            assert not future.done()
            publish_terminal(marker, reason)
            assert future.result(timeout=2) == reason
    assert handled == [b'a'] * count


def test_deadline_without_host_decision(tmp_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(tmp_path / 'sock'))
        listener.listen(1)
        with pytest.raises(TimeoutError):
            serve_until_terminal(listener, lambda peer: pytest.fail('unexpected peer'),
                                 deadline=time.monotonic()+0.12, path=tmp_path / 'terminal')


@pytest.mark.parametrize('mode', [0o755, 0o770])
def test_private_socket_refuses_shared_directory(tmp_path, mode):
    from qaforge.target_lifecycle import serve_private_socket
    shared = tmp_path / 'shared'
    shared.mkdir()
    shared.chmod(mode)
    with pytest.raises(ValueError):
        serve_private_socket(shared / 'socket', lambda peer: None,
                             deadline=time.monotonic()+1, path=tmp_path / 'terminal')
    assert not (shared / 'socket').exists()


def test_private_socket_refuses_stale_entry(tmp_path):
    from qaforge.target_lifecycle import serve_private_socket
    shared = tmp_path / 'private'
    shared.mkdir(mode=0o700)
    address = shared / 'socket'
    address.write_text('stale')
    with pytest.raises(OSError):
        serve_private_socket(address, lambda peer: None,
                             deadline=time.monotonic()+1, path=tmp_path / 'terminal')
    assert address.read_text() == 'stale'


def test_private_socket_can_finish_without_connections(tmp_path):
    from qaforge.target_lifecycle import serve_private_socket
    from threading import Event
    shared = tmp_path / 'private'
    shared.mkdir(mode=0o700)
    address, marker = shared / 'socket', tmp_path / 'terminal'
    ready = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(serve_private_socket, address, lambda peer: pytest.fail('unexpected peer'),
                             deadline=time.monotonic()+3, path=marker, ready=ready.set)
        assert ready.wait(1)
        assert address.stat().st_mode & 0o777 == 0o600
        assert not future.done()
        publish_terminal(marker, 'completed')
        assert future.result(timeout=2) == 'completed'
