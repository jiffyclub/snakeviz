import cProfile
import os
import glob
import shlex
import subprocess as sp
import tempfile
import time
from unittest import mock
from contextlib import contextmanager
from urllib.parse import quote

import pytest
import requests

from snakeviz import VERSION
from snakeviz import cli


@contextmanager
def snakeviz(fname, port=None):
    if port:
        args = f'snakeviz -s --port {port}'
    else:
        args = 'snakeviz -s'

    args += ' ' + fname

    p = sp.Popen(shlex.split(args))
    # give server time to start up
    time.sleep(3)
    yield
    p.terminate()


@pytest.fixture(scope='module')
def prof(request):
    with tempfile.NamedTemporaryFile() as f:
        fname = f.name
    cProfile.runctx('glob.glob("*")', {}, {'glob': glob}, fname)

    def fin():
        if os.path.exists(fname):
            os.remove(fname)
    request.addfinalizer(fin)

    return fname


@pytest.fixture(scope='module', params=[None, 9999])
def port(request):
    return request.param


def snakeviz_url(path, port):
    return 'http://localhost:{}/snakeviz/{}'.format(
        port or 8080,  # default port for snakeviz
        quote(path))


def test_snakeviz_profile(prof, port):
    url = snakeviz_url(prof, port)

    with snakeviz(prof, port=port):
        result = requests.get(url)

    result.raise_for_status()
    assert 'SnakeViz' in result.text


def test_snakeviz_dir(tmpdir, port):
    tmpdir.join('file.txt').write('contents')
    tmpdir.mkdir('subdir')
    url = snakeviz_url(str(tmpdir), port)

    with snakeviz(str(tmpdir), port=port):
        result = requests.get(url)
    result.raise_for_status()

    assert 'file.txt' in result.text
    assert 'subdir/' in result.text


def test_cli_uses_port_bound_by_fallback_server(prof, capsys):
    fallback_socket = mock.Mock()
    fallback_socket.getsockname.return_value = ("127.0.0.1", 45123)
    fallback_server = mock.Mock(_sockets={1: fallback_socket})
    loop = mock.Mock()
    loop.start.side_effect = KeyboardInterrupt

    with mock.patch.object(cli, "random_ports", return_value=iter([65535, 65536])), \
            mock.patch("snakeviz.main.app.listen", side_effect=[OSError, fallback_server]), \
            mock.patch("tornado.ioloop.IOLoop.instance", return_value=loop):
        assert cli.main(["--server", "--port", "65535", prof]) == 0

    output = capsys.readouterr().out
    assert "snakeviz web server started on 127.0.0.1:45123" in output
    assert "http://127.0.0.1:45123/snakeviz/" in output


def test_version():
    vcall = sp.Popen(
        ['snakeviz', '--version'], stdout=sp.PIPE, stderr=sp.PIPE)
    out, err = vcall.communicate()
    # in Python <= 3.3 this comes out on stderr, otherwise on stdout
    assert VERSION in out.decode('utf-8') or \
        VERSION in err.decode('utf-8')
