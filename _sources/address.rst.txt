Syslog Address
==============

`hat-syslog` references syslog servers with URL-like addresses:

+-----------------------------+------------------------------------+-------------+
| Address                     | Transport                          | Framing     |
+=============================+====================================+=============+
| ``tcp://<host>:<port>``     | TCP                                | `RFC 6587`_ |
+-----------------------------+------------------------------------+-------------+
| ``udp://<host>:<port>``     | UDP                                | `RFC 5426`_ |
+-----------------------------+------------------------------------+-------------+
| ``tcp+tls://<host>:<port>`` | TLS over TCP                       | `RFC 5425`_ |
+-----------------------------+------------------------------------+-------------+
| ``unix:<path>``             | Unix domain stream socket          | `RFC 6587`_ |
+-----------------------------+------------------------------------+-------------+
| ``unixgram:<path>``         | Unix domain datagram socket        | `RFC 5426`_ |
+-----------------------------+------------------------------------+-------------+
| ``unix+tls:<path>``         | TLS over Unix domain stream socket | `RFC 5425`_ |
+-----------------------------+------------------------------------+-------------+

``<host>`` is host name or IP address (IPv6 address enclosed in square
brackets), ``<port>`` is port number and ``<path>`` is absolute or relative
path to socket file. Unix domain socket path can also be written as
``<scheme>://<abspath>`` and can contain percent-encoded characters (e.g.
``%20`` for space).


.. _RFC 5425: https://www.rfc-editor.org/info/rfc5425/
.. _RFC 5426: https://www.rfc-editor.org/info/rfc5426/
.. _RFC 6587: https://www.rfc-editor.org/info/rfc6587/
