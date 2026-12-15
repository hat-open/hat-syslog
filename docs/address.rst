Syslog Address
==============

`hat-syslog` uses URL-like strings for referencing Syslog addresses:

* ``tcp://<host>:<port>``

  TCP based communication as defined by `RFC 6587`_ where ``<host>`` represents
  host name or IP address and ``<port>`` represents TCP port.

* ``udp://<host>:<port>``

  UDP based communication as defined by `RFC 5426`_ where ``<host>`` represents
  host name or IP address and ``<port>`` represents UDP port.

* ``unix:<path>``

  Stream based communication (`RFC 6587`_) where TCP is replaced with Unix
  domain sockets. ``<path>`` represents absolute or relative file system path
  to socket.

* ``unixgram:<path>``

  Datagram based communication (`RFC 5426`_) where UDP is replaced with Unix
  domain sockets. ``<path>`` represents absolute or relative file system path
  to socket.

* ``tcp+tls://<host>:<port>``

  TCP based communication with additional TLS layer as defined by `RFC 5425`_.
  ``<host>`` represents host name or IP address and ``<port>`` represents TCP
  port.

* ``unix+tls:<path>``

  Stream based communication on Unix Domain Sockets with additional TLS layer.
  ``<path>`` represents absolute or relative file system path
  to socket.


In case of Unix domain sockets, additional format ``<scheme>://<abspath>`` is
also supported (``<abspath>`` represents absolute file path).


.. _RFC 5425: https://www.rfc-editor.org/info/rfc5425/
.. _RFC 5426: https://www.rfc-editor.org/info/rfc5426/
.. _RFC 6587: https://www.rfc-editor.org/info/rfc6587/
