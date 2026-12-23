;*---------------------------------------------------------------------------
;  :Program.	Skizzo2.asm
;  :Contents.	Slave for "Skizzo Demo 2" by Gnu Design (Computer Crossroads 1993)
;  :Author.	4RCH4N63L-1111
;  :Version.	1.0
;  :History.	1.0 initial release
;  :Requires.	WHDLoad 10+, disk images "disk.1" - "disk.4" (901120 bytes each)
;  :Copyright.	Public Domain
;  :Language.	68000 Assembler
;  :Translator.	tools/asm68k.py (vasmm68k_mot -Fhunkexe -nosym should work too)
;---------------------------------------------------------------------------*
;
; How the original disks work:
;
;  The four disks use Tax's "Protection & Trackloader System V5.1": standard
;  AmigaDOS-format sectors without a filesystem.
;
;  bootblock	reads $3e00 bytes from disk 1 offset $1a00 to $50000 (the loader,
;		a small library: jump table below $500ca), then
;		  jsr -6(a6)	init: probes Kickstart, chipset, CPU, FPU, PAL,
;				exec's memory list, drives (disk.resource), takes
;				over the machine, allocates its stacks, installs
;				its exception vectors
;		  jsr -$c(a6)	copies itself to $5080 (a6 = $514a from now on)
;		  jsr -$48(a6)	reads the directory (disk 1, sectors 3-12)
;		  jsr -$42(a6)	loads file "NOTE", jumps to it with a1 = loader
;  loader	-$12..-$2a cache control (movec, only on 68020+), -$30 drive
;		detection, -$36 alloc, -$3c free, -$42 load file d0 = id,
;		-$48 read directory, -$4e/-$54 drive motor on/off
;		Files ("NOTE", "INTR", "DEMO", "MD01" ...) live on all four disks,
;		XOR-encrypted with "SzII", start with "DSK1".."DSK4", and most are
;		packed ("GP11"). A file on another disk makes the loader ask for
;		that disk.
;		Memory: the loader manages chip/slow/fast regions itself, taken
;		from exec's memory list; it uses 1 MB in total: 512K chip + 512K
;		slow/fast, or chip $7976-$100000 on a machine with more chip.
;
; Patches (all in the loader, made in the $50000 copy before it relocates):
;  - init replaced by the slave: the same variables are set without exec
;    (Kickstart 40, CPU reported as 68000 so the loader never runs movec,
;    memory as on a 1 MB A500: chip $7976-$80000 plus 512K "slow" memory,
;    which is WHDLoad's ExpMem; one drive, PAL), then the loader's own stack
;    and vector setup is repeated
;  - low-level sector reader ($514a8) -> resload_DiskLoad, with the "SzII"
;    decryption and checksum of the original
;  - "insert disk n" ($50eb6) -> switch disk image, retry; asking again for
;    the disk already in use means the images were swapped: quit with a
;    message
;  - drive motor/seek/detection routines -> no hardware access
;  - cache control -> resload_FlushCache
;  - load file: after NOTE, INTR, DEMO, EGFX and ENDE load, they are patched
;    (_ptab):
;    - every "move.w #$7fff,INTENA" keeps PORTS on, for the quit key
;    - INTR $234: its exit switched DMA off just after its level 3 handler
;      started a blit, then waited for that blit forever (fast CPUs)
;    - INTR $206: wait until the music has drawn the "SKIZZO DEMO 2" logo
;      and show it LOGO_FRAMES frames (instant loading skipped it)
;    - DEMO $1fd2/$279c: the counter effect re-read the current part's
;      copper file every frame; a part switch while it ran made it write
;      into the next part's file and crash (68040)
;---------------------------------------------------------------------------*

	INCDIR	Includes:
	INCLUDE	whdload.i
	INCLUDE	whdmacros.i

	IFD	BARFLY
	OUTPUT	"Skizzo2.slave"
	BOPT	O+			;enable optimizing
	BOPT	OG+			;enable optimizing
	BOPT	ODd-			;disable mul optimizing
	BOPT	ODe-			;disable mul optimizing
	BOPT	w4-			;disable 64k warnings
	SUPER
	ENDC

CHIPMEMSIZE	= $80000
EXPMEMSIZE	= $80000
LDR		= $50000		;loader as loaded by the bootblock
RELOC		= $50000-$5080		;subtract to get the relocated address
LBASE		= LDR+$ca		;library base before relocation (a4 in init)
INTENA_CLR	= $3ff7			;"all interrupts off", but INTEN and PORTS stay on
LOGO_FRAMES	= 250			;intro logo held 5 s (PAL), as while loading from floppy
WD_TICKS	= 650			;debug watchdog: CIA-A timer B ticks (~92 ms)

;============================================================================

_base		SLAVE_HEADER			;ws_Security + ws_ID
		dc.w	10			;ws_Version
		dc.w	WHDLF_Disk|WHDLF_NoError|WHDLF_EmulTrap|WHDLF_ClearMem	;ws_flags
		dc.l	CHIPMEMSIZE		;ws_BaseMemSize
		dc.l	0			;ws_ExecInstall
		dc.w	_start-_base		;ws_GameLoader
		dc.w	0			;ws_CurrentDir
		dc.w	0			;ws_DontCache
_keydebug	dc.b	0			;ws_keydebug
_keyexit	dc.b	$59			;ws_keyexit = F10
_expmem		dc.l	EXPMEMSIZE		;ws_ExpMem
		dc.w	_name-_base		;ws_name
		dc.w	_copy-_base		;ws_copy
		dc.w	_info-_base		;ws_info

;============================================================================

_name		dc.b	"Skizzo Demo 2",0
_copy		dc.b	"1993 Gnu Design",0
_info		dc.b	"installed by 4RCH4N63L-1111",10
		dc.b	"Version 1.0 (23.12.2026)",0
		EVEN

_resload	dc.l	0
_disk		dc.l	1			;disk image the "drive" holds

;============================================================================
; entry: a0 = resload base, supervisor mode

_start		lea	_resload(pc),a1
		move.l	a0,(a1)

	;what the bootblock does: $3e00 bytes from disk 1 offset $1a00 to $50000
		move.l	#$1a00,d0
		move.l	#$3e00,d1
		moveq	#1,d2
		lea	LDR,a0
		move.l	_resload(pc),a2
		jsr	resload_DiskLoad(a2)
		IFD	DEBUG
		move.w	#$f00,$dff180
		ENDC

	;check it is the loader we know
		cmp.l	#$000000ca,LDR
		bne	_wrongver
		cmp.l	#$0c96454e,LDR+$cb2		;cmpi.l #"END!",(a6)
		bne	_wrongver
		cmp.l	#$48e73ffe,LDR+$14a8		;low-level reader
		bne	_wrongver
		cmp.l	#$41fa0fb3,LDR+$eb6		;"insert disk" handler
		bne	_wrongver

		bsr	_patchldr
		bsr	_init
		bsr	_kbinit
		IFD	DEBUG
		move.w	#$0f0,$dff180
		ENDC

	;the rest of the bootblock, in user mode like the original
		move.w	#0,sr
		lea	LDR,a0
		lea	LBASE,a6
		jsr	-$c(a6)			;relocate to $5080, a6 = $514a
		IFD	DEBUG
		move.w	#$00f,$dff180
		ENDC
		jsr	-$48(a6)		;read directory
		IFD	DEBUG
		move.w	#$ff0,$dff180
		ENDC
		move.l	#$4e4f5445,d0		;"NOTE"
		moveq	#0,d1
		sub.l	a0,a0
		sub.l	a1,a1
		jsr	-$42(a6)
		IFD	DEBUG
		move.w	#$f0f,$dff180
		ENDC
		move.l	d0,a0
		move.l	a6,a1
		jmp	(a0)

;----------------------------------------------------------------------------
; patch the loader at $50000 (it copies itself to $5080 afterwards; only
; absolute jumps into the slave are used, so the patches survive the copy)

_patchldr	lea	_read(pc),a1
		lea	LDR+$14a8,a0		;low-level sector reader
		bsr	_jmp
		lea	_chgdisk(pc),a1
		lea	LDR+$eb6,a0		;"insert disk n" handler
		bsr	_jmp
		lea	_drives(pc),a1
		lea	LDR+$1306,a0		;-$30 drive detection (disk.resource)
		bsr	_jmp
		move.l	#$76004e75,LDR+$15b8	;-$4e drive on: moveq #0,d3 / rts
		move.w	#$4e75,LDR+$15e0	;-$54 drive off: rts
		move.w	#$4e75,LDR+$161c	;seek track 0: rts
	;cache control (-$12..-$2a and internal calls): the common code at
	;$504b2 tests the CPU and runs movec; flush through WHDLoad instead
		move.w	#$4eb9,LDR+$4b2		;jsr _flush
		pea	_flush(pc)
		move.l	(a7)+,LDR+$4b4
		move.w	#$600c,LDR+$4b8		;bra.b $504c6: movem/rts
	;-$42 load file: through the slave, which patches some files
		pea	_loadfile(pc)
		move.l	(a7)+,LDR+$88+2
	;keep the keyboard interrupt on (relocation and directory read)
		move.w	#INTENA_CLR,LDR+$432+2	;move.w #$7fff,$9a(a1)
		move.w	#INTENA_CLR,LDR+$13f4+2	;move.w #$7fff,$dff09a
		rts

; a0 = where, a1 = target: write jmp target.l
_jmp		move.w	#$4ef9,(a0)+
		move.l	a1,(a0)
		rts

;----------------------------------------------------------------------------
; the loader's init (-6, $5011c) without exec and without probing hardware
; that is not there

_init		lea	$dff000,a5
		lea	LBASE,a4
		move.w	#$7fff,$96(a5)
		move.w	#$7fff,$9a(a5)
		move.w	#$7fff,$9c(a5)
		clr.l	$0.w
	;bitplane pointer of the loader's message screen copper list
		lea	LDR+$1a6e,a0
		move.l	#$7c800,d0
		move.w	d0,6(a0)
		swap	d0
		move.w	d0,2(a0)
		move.w	#40,(a4)		;Kickstart version
		jsr	LDR+$21c		;chipset from VPOSR/DENISEID -> 2(a4)
		move.l	#$109a0,4(a4)		;CPU: 68000 (no movec in the loader)
		clr.l	8(a4)			;no FPU
		clr.l	$c(a4)
		cmp.w	#2,2(a4)
		bne.b	.noaga
		move.w	#$c00,$106(a5)		;AGA: BPLCON3, FMODE as the original
		move.w	#0,$1fc(a5)
.noaga		sf	LDR+$1bdf		;PAL
	;memory: what the original sets up on an A500 with 512K chip and 512K
	;slow memory (the demo plays fully like that); WHDLoad's ExpMem is the
	;"slow" memory
		lea	LDR+$1aa6,a0		;chip regions
		move.l	#$7976,(a0)+		;start (below: vectors, buffers, loader)
		move.l	#CHIPMEMSIZE,(a0)+	;end
		clr.l	(a0)+			;allocation list
		moveq	#-1,d0
		move.l	d0,(a0)
		lea	LDR+$1b06,a0		;slow regions
		move.l	_expmem(pc),d1
		move.l	d1,(a0)+
		add.l	#EXPMEMSIZE,d1
		move.l	d1,(a0)+
		clr.l	(a0)+
		move.l	d0,(a0)
		move.l	d0,LDR+$1b66		;no fast memory
		move.l	#CHIPMEMSIZE,$2e(a4)	;sizes (NOTE shows them)
		move.l	#CHIPMEMSIZE,$32(a4)
		move.l	#EXPMEMSIZE,$3a(a4)
		move.l	#EXPMEMSIZE,$3e(a4)
		clr.l	$46(a4)
		clr.l	$4a(a4)
		move.w	#1,LDR+$dc		;drives: DF0 only
	;the loader's stacks: $5000 bytes chip, USP +$2800, SSP +$5000
		move.l	#$5000,d0
		moveq	#1,d1
		jsr	LDR+$aba
		move.l	d0,a0
		add.l	#$2800,a0
		move.l	a0,usp
		add.l	#$2800,a0
		move.l	(a7)+,a1		;our return address
		move.l	a0,a7
	;exception vectors $8-$fc into the relocated loader ($501c2)
		lea	$8.w,a0
		lea	LDR+$32a,a2
		moveq	#$3d,d0
.vec		move.l	(a2)+,d1
		lsr.l	#2,d1
		add.l	#$53aa,d1
		move.l	d1,(a0)+
		dbf	d0,.vec
		jmp	(a1)

;----------------------------------------------------------------------------
; -$30: drive detection -> DF0 only

_drives		move.w	#1,$515c		;$500dc relocated
		rts

;----------------------------------------------------------------------------
; replacement for the low-level reader at $514a8
; a0 = destination, d6 = first sector, d5 = end sector (exclusive),
; d4 = expected checksum (sum of the decrypted longs)
; out: d0 = 0 (ok) or -2 (checksum error), d1 = checksum

_read		movem.l	d2-d7/a0-a6,-(a7)
		ext.l	d5
		ext.l	d6
		move.l	d5,d7
		sub.l	d6,d7
		ble.b	.empty
		move.l	d6,d0
		mulu	#512,d0			;offset
		move.l	d7,d1
		mulu	#512,d1			;length
		move.l	_disk(pc),d2
		move.l	a0,-(a7)
		move.l	_resload(pc),a2
		jsr	resload_DiskLoad(a2)
		move.l	(a7)+,a0
	;decrypt (the key is 0 while the directory is read) and add up
		mulu	#128,d7
		subq.l	#1,d7
		move.l	$5172,d2		;key ($500f2 relocated)
		moveq	#0,d1
.dec		move.l	(a0),d0
		eor.l	d2,d0
		move.l	d0,(a0)+
		add.l	d0,d1
		subq.l	#1,d7
		bpl.b	.dec
		bra.b	.sum
.empty		moveq	#0,d1
.sum		moveq	#0,d0
		cmp.l	d4,d1
		beq.b	.ok
		moveq	#-2,d0
.ok		movem.l	(a7)+,d2-d7/a0-a6
		rts

;----------------------------------------------------------------------------
; replacement for the "insert disk" handler at $50eb6
; a6 = directory entry, $c(a6) = disk number "1".."4"

_chgdisk	moveq	#0,d0
		move.b	$c(a6),d0
		sub.b	#$30,d0
		lea	_disk(pc),a0
		cmp.l	(a0),d0			;already that image: it is the wrong
		beq.b	.wrong			;disk (images swapped)
		move.l	d0,(a0)
		jmp	$50d6a-RELOC		;read the file again
.wrong		add.b	#$30,d0
		lea	_wrongdisk(pc),a0
		move.b	d0,5(a0)		;"disk.?"
		move.b	d0,19(a0)		;"disk ?"
		pea	_wrongdisk(pc)
		pea	TDREASON_FAILMSG
		move.l	_resload(pc),-(a7)
		addq.l	#resload_Abort,(a7)
		rts

_wrongdisk	dc.b	"disk.? is not disk ? of Skizzo Demo 2",0
		EVEN

;----------------------------------------------------------------------------
; keyboard: level 2 interrupt from CIA-A serial port; the demo switches all
; interrupts off now and then, the patches below keep PORTS on

_kbinit		lea	_level2(pc),a0
		move.l	a0,$68.w		;was the loader's "level 2" error
		lea	$bfe001,a1
		move.b	#$7f,$d00(a1)		;CIA-A ICR: all off
		tst.b	$d00(a1)
		and.b	#$bf,$e00(a1)		;CRA: serial port input
		move.b	#$88,$d00(a1)		;CIA-A ICR: SP on
		IFD	DEBUG
		move.b	#$ff,$600(a1)		;debug watchdog: timer B continuous,
		move.b	#$ff,$700(a1)		;longest period (~92 ms)
		move.b	#$11,$f00(a1)
		move.b	#$82,$d00(a1)		;ICR: TB on
		ENDC
		move.w	#$0008,$dff09c
		move.w	#$c008,$dff09a
		rts

_level2		movem.l	d0-d2/a0-a1,-(a7)
		lea	$bfe001,a1
		move.b	$d00(a1),d0		;CIA-A ICR (reading clears it)
		IFD	DEBUG
		btst	#1,d0			;timer B: watchdog
		beq.b	.nowd
		lea	_wdcnt(pc),a0
		addq.l	#1,(a0)
		cmp.l	#WD_TICKS,(a0)
		beq.b	.dump
.nowd
		ENDC
		btst	#3,d0			;SP: a key
		beq.b	.end
		move.b	$c00(a1),d0		;SDR
		not.b	d0
		ror.b	#1,d0			;raw key code
		or.b	#$40,$e00(a1)		;handshake: SP output, low
		moveq	#3-1,d1			;hold it for 3 raster lines
.line		move.b	$dff006,d2
.wait		cmp.b	$dff006,d2
		beq.b	.wait
		dbf	d1,.line
		and.b	#$bf,$e00(a1)		;SP back to input
		cmp.b	_keyexit(pc),d0
		beq	_exit
.end		move.w	#8,$dff09c
		move.w	#8,$dff09c		;twice for fast CPUs / A4000
		movem.l	(a7)+,d0-d2/a0-a1
		rte
		IFD	DEBUG
.dump		move.w	20(a7),-(a7)		;stack: d0-d2/a0-a1, SR, PC
		clr.w	-(a7)			;SR as a long
		move.l	26(a7),-(a7)		;PC
		pea	TDREASON_DEBUG
		move.l	_resload(pc),-(a7)
		addq.l	#resload_Abort,(a7)
		rts
_wdcnt		dc.l	0
		ENDC

;----------------------------------------------------------------------------
; -$42 load file: d0 = id, d1 = 0 (load) or 1 (only read into memory)
; out: d0 = address (unpacked, relocated), d1 = size, d2 = memory type

_loadfile	move.l	d1,-(a7)
		move.l	d0,-(a7)
		jsr	$50c8c-RELOC		;the loader's own routine
		movem.l	d0-d2/a0-a2,-(a7)
		tst.l	d0
		beq.b	.done
		tst.l	6*4+4(a7)		;only read: nothing to patch yet
		bne.b	.done
		move.l	d0,a0
		move.l	6*4(a7),d0		;id
		lea	_ptab(pc),a1
.find		move.l	(a1)+,d1
		beq.b	.done
		move.w	(a1)+,d2
		cmp.l	d0,d1
		bne.b	.find
		lea	_base(pc),a2
		jsr	0(a2,d2.w)
		bsr	_flush
.done		movem.l	(a7)+,d0-d2/a0-a2
		addq.l	#8,a7
		tst.l	d0
		rts

_ptab		dc.l	$4e4f5445		;NOTE (raw: offsets as in the file)
		dc.w	_pnote-_base
		dc.l	$494e5452		;INTR (OBJT: file offset - 8)
		dc.w	_pintr-_base
		dc.l	$44454d4f		;DEMO
		dc.w	_pdemo-_base
		dc.l	$45474658		;EGFX
		dc.w	_pegfx-_base
		dc.l	$454e4445		;ENDE
		dc.w	_pende-_base
		dc.l	0

; a0 = file, d0 = offset of a "move.w #$7fff,INTENA" whose immediate is at +2
_intena		cmp.w	#$7fff,2(a0,d0.w)
		bne	_wrongver
		move.w	#INTENA_CLR,2(a0,d0.w)
		rts

_pnote		move.w	#$7a,d0
		bsr	_intena
		move.w	#$122,d0
		bra	_intena

_pintr		move.w	#$1a4,d0
		bsr	_intena
	;exit ($234): after a frame wait it switches DMA off, at the moment its
	;level 3 handler has just started a blit, restores the loader's DMACON
	;(no blitter) and turns VERTB back on with its own handler: the next
	;interrupt waits forever for that blit (fast CPUs). Finish the blit
	;first and give the level 3 vector back to the loader.
		cmp.l	#$3d7c7fff,$234(a0)
		bne	_wrongver
		move.w	#$4eb9,$234(a0)		;jsr _intrend
		pea	_intrend(pc)
		move.l	(a7)+,$236(a0)
	;the logo is drawn in stages that the music triggers; the main code
	;loads DEMO and MD01 meanwhile and then fades the logo out. From floppy
	;that took ~25 s; instant loading faded out before the logo was drawn.
	;Wait for the logo, then hold it.
		cmp.l	#$08390006,$206(a0)	;btst #6,$bfe001 (skip with LMB)
		bne	_wrongver
		lea	_intrbase(pc),a1
		move.l	a0,(a1)
		move.w	#$4eb9,$206(a0)		;jsr _intrwait
		pea	_intrwait(pc)
		move.l	(a7)+,$208(a0)
		move.w	#$4e71,$20c(a0)
		rts

; out: Z set = left mouse button (skip), Z clear = logo shown long enough
_intrwait	movem.l	d0/a0,-(a7)
		move.l	_intrbase(pc),a0
.logo		btst	#6,$bfe001
		beq.b	.out
		tst.w	$215a(a0)		;set when the last logo stage is drawn
		beq.b	.logo
		tst.b	$215d(a0)
		bne.b	.logo
		move.w	#LOGO_FRAMES-1,d0
.hold		btst	#6,$bfe001
		beq.b	.out
		bsr	_vbl
		dbf	d0,.hold
		moveq	#1,d0			;Z clear
.out		movem.l	(a7)+,d0/a0		;movem leaves the flags alone
		rts

; wait for the start of the next frame
_vbl		btst	#0,$dff005
		beq.b	_vbl
.v		btst	#0,$dff005
		bne.b	.v
		rts

_intrbase	dc.l	0

_intrend	move.w	#INTENA_CLR,$9a(a6)	;what it replaces
		bsr	_waitblit
		move.l	#$6510,$6c.w		;loader's level 3 handler ($51490)
		rts

_waitblit	tst.b	$dff002			;first read can be stale on old Agnus
.wait		btst	#6,$dff002
		bne.b	.wait
		rts

_pdemo		move.w	#$b0,d0
		bsr	_intena
		move.w	#$144,d0
		bsr	_intena
		move.w	#$1606,d0
		bsr	_intena
	;counter effect (level 3, $2790): it re-reads the current copper file
	;($62fc) every frame and writes into it at the offset in its first long.
	;If the music switches parts while it runs, it writes through the new
	;file's header (GC11: offset 0) and the next frame jumps to a garbage
	;address (68040). Keep the file the effect started with, and end the
	;effect when the part changes.
		cmp.l	#$227a4328,$1fd2(a0)
		bne	_wrongver
		cmp.l	#$207a3b5e,$279c(a0)
		bne	_wrongver
		lea	_demobase(pc),a1
		move.l	a0,(a1)
		move.w	#$4eb9,$1fd2(a0)
		pea	_cntstart(pc)
		move.l	(a7)+,$1fd4(a0)
		move.w	#$4e71,$1fd8(a0)
		move.w	#$4eb9,$279c(a0)
		pea	_cntframe(pc)
		move.l	(a7)+,$279e(a0)
		move.w	#$4e71,$27a2(a0)
		rts

; replaces movea.l $62fc(pc),a1 / adda.l (a1),a1 at the effect's start
_cntstart	move.l	a2,-(a7)
		move.l	_demobase(pc),a1
		move.l	$62fc(a1),a1
		lea	_cntgc(pc),a2
		move.l	a1,(a2)
		move.l	(a7)+,a2
		add.l	(a1),a1
		rts

; replaces movea.l $62fc(pc),a0 / adda.l (a0),a0 in the per-frame routine
_cntframe	move.l	_demobase(pc),a0
		move.l	$62fc(a0),a0
		cmp.l	_cntgc(pc),a0
		bne.b	.stop
		tst.l	(a0)
		beq.b	.stop
		add.l	(a0),a0
		rts
.stop		move.l	_demobase(pc),a0
		clr.b	$63c8(a0)		;effect off, as at its normal end
		addq.l	#4,a7
		rts				;out of the per-frame routine

_demobase	dc.l	0
_cntgc		dc.l	0

_pegfx		move.w	#$118,d0
		bra	_intena

_pende		move.w	#$100,d0
		bsr	_intena
		move.w	#$3d8,d0
		bra	_intena

;----------------------------------------------------------------------------

_exit		pea	TDREASON_OK
		move.l	_resload(pc),-(a7)
		addq.l	#resload_Abort,(a7)
		rts

;----------------------------------------------------------------------------

_flush		move.l	a2,-(a7)
		move.l	_resload(pc),a2
		jsr	resload_FlushCache(a2)
		move.l	(a7)+,a2
		rts

_wrongver	pea	TDREASON_WRONGVER
		move.l	_resload(pc),-(a7)
		addq.l	#resload_Abort,(a7)
		rts

		END
