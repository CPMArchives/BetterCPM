# BetterCP/M family engineering principle

Design services for Standard and Banked together. Share data definitions,
validation, menu language and implementation wherever the machines permit it.
Keep hardware and operating-system differences in target adapters. Expose
only the operations a machine supports. Document each target's limits.

## CONFIG

* A physical or virtual device defines capabilities. One host such as IDE0 or
  USB0 can provide several devices. Firmware unit numbers are diagnostic.
* A format describes media and filesystem layout in DISK.FDF.
* A logical drive binds one format to one device. Several letters can give
  different interpretations of the same medium.
* The current medium is a disk, slice or mounted file. Changing the binding
  must never implicitly format, erase or copy the medium.

C shows each device with all its assigned letters. Offer mechanical timing
only for a real drive. Virtual drives can constrain tracks, sides and density.
A native slice accepts only the layout its driver supports. Omit host details
on systems without a host layer.

D edits one binding. Preserve other letters when changing a binding. Before
changing shared hardware identify affected letters and protect the boot path
and active media. Validate at the utility and BIOS boundaries. Matching size
and capabilities cannot prove the identity of a raw image.

Keep the shared CONFIG includes in src/utilities/disk identical across both
repositories. device-list.inc renders C. assign-table.inc renders the D
selector. assign.inc owns the draft and compatible-format picker. run-fdb.inc
loads the workbench into the transient area. Keep catalogue tools in sync.
Each adapter supplies the device count, letter mask and
description. Exercise floppy-only and mixed configurations. Keep presentation
code transient and qualify Banked with a 63,488-byte COM after reconfiguration.
