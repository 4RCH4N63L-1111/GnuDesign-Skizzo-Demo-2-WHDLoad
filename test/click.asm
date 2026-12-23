; click - feed mouse and keyboard events to Intuition through input.device,
; for driving Workbench programs in emulation from a script (test tool).
;   click M x y       move the pointer to x,y on the front screen
;   click C x y       move there and click the left button
;   click D x y       move there and double-click
;   click K code qual press and release raw key "code" with qualifier "qual"
; Numbers are decimal.  Assemble: python3 tools/asm68k.py test/click.asm <whdload.i> click

start:	move.l	a0,a3			; arguments
	lea	vars(pc),a4
	move.l	4.w,a6
	lea	dosname(pc),a1
	moveq	#36,d0
	jsr	-552(a6)		; OpenLibrary
	move.l	d0,0(a4)
	beq	fail
	lea	intname(pc),a1
	moveq	#36,d0
	jsr	-552(a6)
	move.l	d0,4(a4)
	beq	fail
	jsr	-666(a6)		; CreateMsgPort
	move.l	d0,8(a4)
	beq	fail
	move.l	d0,a0
	moveq	#48,d0
	jsr	-654(a6)		; CreateIORequest
	move.l	d0,12(a4)
	beq	fail
	lea	inpname(pc),a0
	moveq	#0,d0
	move.l	12(a4),a1
	moveq	#0,d1
	jsr	-444(a6)		; OpenDevice
	tst.l	d0
	bne	fail

.sp:	move.b	(a3),d2			; command letter
	cmp.b	#$20,d2
	bne	.cmd
	addq.l	#1,a3
	bra	.sp
.cmd:	addq.l	#1,a3
	and.b	#$df,d2			; upper case
	bsr	num
	move.l	d0,d3
	bsr	num
	move.l	d0,d4
	cmp.b	#$4b,d2			; K
	beq	key
	bsr	moveto
	cmp.b	#$4d,d2			; M
	beq	done
	bsr	click
	cmp.b	#$44,d2			; D
	bne	done
	bsr	click
	bra	done

key:	lea	ev(pc),a1
	bsr	clrev
	move.b	#1,4(a1)		; IECLASS_RAWKEY
	move.w	d3,6(a1)
	move.w	d4,8(a1)
	bsr	send
	bsr	pause
	lea	ev(pc),a1
	bsr	clrev
	move.b	#1,4(a1)
	or.w	#$80,d3			; key up
	move.w	d3,6(a1)
	move.w	d4,8(a1)
	bsr	send
	bsr	pause

done:	move.l	12(a4),a1
	jsr	-450(a6)		; CloseDevice
	move.l	12(a4),a0
	jsr	-660(a6)		; DeleteIORequest
	move.l	8(a4),a0
	jsr	-672(a6)		; DeleteMsgPort
	move.l	4(a4),a1
	jsr	-414(a6)		; CloseLibrary
	move.l	0(a4),a1
	jsr	-414(a6)
	moveq	#0,d0
	rts
fail:	moveq	#20,d0
	rts

moveto:	lea	pp(pc),a0		; struct IEPointerPixel
	move.l	4(a4),a1
	move.l	60(a1),0(a0)		; IntuitionBase->FirstScreen
	move.w	d3,4(a0)
	move.w	d4,6(a0)
	lea	ev(pc),a1
	bsr	clrev
	move.b	#$13,4(a1)		; IECLASS_NEWPOINTERPOS
	move.b	#1,5(a1)		; IESUBCLASS_PIXEL
	move.l	a0,10(a1)		; ie_EventAddress
	bsr	send
	bra	pause

click:	lea	ev(pc),a1
	bsr	clrev
	move.b	#2,4(a1)		; IECLASS_RAWMOUSE
	move.w	#$68,6(a1)		; IECODE_LBUTTON
	move.w	#$c000,8(a1)		; RELATIVEMOUSE | LEFTBUTTON
	bsr	send
	bsr	pause
	lea	ev(pc),a1
	bsr	clrev
	move.b	#2,4(a1)
	move.w	#$e8,6(a1)		; button up
	move.w	#$8000,8(a1)
	bsr	send
	bra	pause

send:	move.l	a1,d0			; a1 = event
	move.l	12(a4),a1
	move.w	#11,28(a1)		; IND_WRITEEVENT
	move.l	#22,36(a1)		; io_Length
	move.l	d0,40(a1)		; io_Data
	jmp	-456(a6)		; DoIO

pause:	move.l	a6,-(sp)
	move.l	0(a4),a6
	moveq	#3,d1
	jsr	-198(a6)		; Delay 3/50 s
	move.l	(sp)+,a6
	rts

clrev:	moveq	#0,d0
	move.l	d0,0(a1)
	move.l	d0,4(a1)
	move.l	d0,8(a1)
	move.l	d0,12(a1)
	move.l	d0,16(a1)
	move.w	d0,20(a1)
	rts

num:	moveq	#0,d0
.sp:	move.b	(a3),d1
	cmp.b	#$20,d1
	bne	.dg
	addq.l	#1,a3
	bra	.sp
.dg:	moveq	#0,d1
	move.b	(a3),d1
	sub.b	#$30,d1
	cmp.b	#9,d1
	bhi	.end
	addq.l	#1,a3
	mulu	#10,d0
	add.l	d1,d0
	bra	.dg
.end:	rts

vars:	dc.l	0,0,0,0
ev:	dc.l	0,0,0,0,0,0
pp:	dc.l	0,0
dosname:	dc.b	"dos.library",0
intname:	dc.b	"intuition.library",0
inpname:	dc.b	"input.device",0
	even
