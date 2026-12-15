Syslog Server
=============

Syslog Server is central concentrator for syslog messages. Additionally, it
provides web user interface for real time monitoring and filtering of log
messages.

Server listens on one or more :doc:`syslog addresses <address>`. Stream
connections support both octet counting and non-transparent framing
(`RFC 6587`_), while each datagram contains single message (`RFC 5426`_).
TLS addresses (`RFC 5425`_) require server certificate
(``--syslog-cert-path``) and, optionally, separate private key
(``--syslog-key-path``). Only messages formatted according to `RFC 5424`_
are accepted - other messages are discarded. Stream connection is closed if
received message is larger than ``--syslog-max-msg-size``.

.. image:: img/syslog_server.png


Running
-------

Syslog Server is implemented as python `hat.syslog.server` package which
can be run with ``hat-syslog-server`` script with additional command line
arguments:

    .. program-output:: python -m hat.syslog.server --help

This application is part of `hat-syslog` python package.


Data backend
------------

All received messages are stored in single SQLite database
(``--db-path``). Once number of messages exceeds ``--db-high-size``, oldest
messages are deleted until ``--db-low-size`` messages remain
(``--db-high-size 0`` disables cleanup).

If ``--db-enable-archive`` is set, messages are copied to new archive
database ``<db-path>.<N>`` prior to deletion (``<N>`` is next number after
highest existing archive number). Archive database has same structure as
original database and can be used as ``--db-path`` for accessing archived
messages.


.. _RFC 5424: https://www.rfc-editor.org/info/rfc5424/
.. _RFC 5425: https://www.rfc-editor.org/info/rfc5425/
.. _RFC 5426: https://www.rfc-editor.org/info/rfc5426/
.. _RFC 6587: https://www.rfc-editor.org/info/rfc6587/
