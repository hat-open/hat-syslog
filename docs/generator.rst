Syslog Generator
================

Syslog generator is application used as simple testing tool responsible
for generating syslog messages that can be sent to
:doc:`Syslog Server <server>`. Messages are sent with
:doc:`Syslog Handler <handler>` (client's options are passed to handler).

Implemented as python `hat.syslog.generator` module which can be run with
``hat-syslog-generator`` script with additional command line arguments:

    .. program-output:: python -m hat.syslog.generator --help

This application is part of `hat-syslog` python package.
