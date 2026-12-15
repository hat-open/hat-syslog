.. |syslog-server-video| image:: https://hat-syslog.hat-open.com/_images/syslog_server.png
    :alt: Syslog Server web UI (click to play demo video)
    :target: https://hat-syslog.hat-open.com/_static/syslog_server.mp4

.. _Syslog Server: https://hat-syslog.hat-open.com/server.html
.. _Syslog Handler: https://hat-syslog.hat-open.com/handler.html
.. _Syslog Generator: https://hat-syslog.hat-open.com/generator.html

.. docs-include-start

.. _online documentation: https://hat-syslog.hat-open.com
.. _git repository: https://github.com/hat-open/hat-syslog.git

.. _RFC 5424: https://www.rfc-editor.org/info/rfc5424/
.. _RFC 5425: https://www.rfc-editor.org/info/rfc5425/
.. _RFC 5426: https://www.rfc-editor.org/info/rfc5426/
.. _RFC 6587: https://www.rfc-editor.org/info/rfc6587/

.. _PyPI project: https://pypi.org/project/hat-syslog
.. _Docker image: https://hub.docker.com/r/bozokopic/hat-syslog

.. _pydoit: https://pydoit.org

.. _Hat Open: https://hat-open.com
.. _Končar Digital: https://www.koncar.hr/en


hat-syslog - Syslog Server and tools
====================================

|syslog-server-video|


About
-----

`hat-syslog` provides server/client tooling based on Syslog logging protocol
as defined by `RFC 5424`_, `RFC 5425`_, `RFC 5426`_ and `RFC 6587`_.

This project includes implementations of:

* `Syslog Server`_

  Central concentrator for syslog messages with web interface for real
  time monitoring and filtering of log messages.

* `Syslog Handler`_

  Implementation of Python's standard library `logging.Handler` based on
  dedicated background logging thread.

* `Syslog Generator`_

  Simple testing tool responsible for generating syslog messages.

For more information see:

* `online documentation`_
* `git repository`_


Runtime requirements
--------------------

* python >=3.10


Install
-------

Python wheel
''''''''''''

`hat-syslog` is available as `PyPI project`_::

    $ pip install hat-syslog


Docker
''''''

Syslog Server is available as `Docker image`_::

    $ mkdir -p ~/.local/share/hat
    $ docker run -p 6514:6514/tcp \
                 -p 6514:6514/udp \
                 -p 23020:23020 \
                 -v $(cd; pwd)/.local/share/hat:/hat-syslog \
                 bozokopic/hat-syslog


Usage
-----

Syslog Server
'''''''''''''

Command `hat-syslog-server` is used for running new Syslog Server instance::

    $ hat-syslog-server

Once server is running, web UI is available at `<http://127.0.0.1:23020>`_.

For additional details and command line options see `Syslog Server`_.


Syslog Handler
''''''''''''''

Example python logging configuration:

.. code:: python

    import logging.config

    logging.config.dictConfig({
        'version': 1,
        'handlers': {
            'syslog': {
                'class': 'hat.syslog.handler.SyslogHandler',
                'addr': 'tcp://127.0.0.1:6514',
                'level': 'DEBUG'}},
        'root': {
            'level': 'INFO',
            'handlers': ['syslog']},
        'disable_existing_loggers': False})

    logger = logging.getLogger(__name__)
    logger.info('spam')

For additional details see `Syslog Handler`_.


Syslog Generator
''''''''''''''''

Command `hat-syslog-generator` is used for running Syslog Generator::

    $ hat-syslog-generator

For additional details and command line options see `Syslog Generator`_.


Build
-----

To install editable installation, together with python development
dependencies, run::

    $ pip install --group dev -e .

Build tool used for `hat-syslog` is `pydoit`_. For listing available doit
tasks, use::

    $ doit list

Default task::

    $ doit

creates wheel package inside `build` directory.


Hat Open
--------

`hat-syslog` is part of `Hat Open`_ project - open-source framework of tools
and libraries for developing applications used for remote monitoring, control
and management of intelligent electronic devices such as IoT devices, PLCs,
industrial automation or home automation systems.

Development of Hat Open and associated repositories is sponsored by
`Končar Digital`_.


License
-------

Copyright 2020-2026 Hat Open AUTHORS

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
