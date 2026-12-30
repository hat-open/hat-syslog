Syslog Handler
==============

Syslog Handler (`hat.syslog.handler.SyslogHandler`) provides implementation
of Python's standard library `logging.Handler`_ interface which sends log
records, encoded as `RFC 5424`_ messages, to syslog server identified by
:doc:`syslog address <address>`. This implementation is part of `hat-syslog`
python package.

Logging should be considered best effort and not critical activity which must
not interfere with other component's functionalities. Because of that, each
handler sends messages from its own background thread:

* log records are queued in queue limited by ``queue_size`` - if queue is
  full, oldest messages are discarded and, once sending is possible, message
  containing number of discarded messages is sent first
* if connection can not be established or is broken, new connection is
  established after ``reconnect_delay`` seconds
* messages larger than ``max_msg_size`` bytes are truncated
* when handler is closed, queued messages are sent if connection is
  established (waiting at most ``close_timeout`` seconds)
* after process fork, child process starts its own background thread

For more information about Python logging, see `Python standard library`_.


API
---

Documentation is available as part of generated API reference:

* `Python hat.syslog.handler module <py_api/hat/syslog/handler.html>`_


.. _RFC 5424: https://www.rfc-editor.org/info/rfc5424/
.. _logging.Handler: https://docs.python.org/3/library/logging.html#handler-objects
.. _Python standard library: https://docs.python.org/3/library/logging.html
