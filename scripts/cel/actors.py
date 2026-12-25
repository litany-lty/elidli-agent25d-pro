"""Two separately exposed animation cels. Coordinates are in the master camera."""
from math import atan2, cos, degrees, hypot, pi, sin, sqrt

from .head import head

INK = '#17222c'
BLUE_INK = '#15323b'
IRON_INK = '#261f29'


def n(value):
    return f'{value:.2f}'.rstrip('0').rstrip('.')


def pt(p):
    return f'{n(p[0])},{n(p[1])}'


def path(d, fill, line='none', width=2):
    return (f'<path d="{d}" fill="{fill}" stroke="{line}" stroke-width="{n(width)}" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def poly(points, fill, line='none', width=2):
    return path('M' + ' L'.join(pt(p) for p in points) + ' Z', fill, line, width)


def line(points, color, width=2):
    return path('M' + ' L'.join(pt(p) for p in points), 'none', color, width)


def circle(x, y, r, color):
    return f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{color}"/>'


def group(items, transform=''):
    return f'<g transform="{transform}">' + ''.join(items) + '</g>'


def at(x, y, items, extra=''):
    return group(items, f'translate({n(x)} {n(y)}) {extra}')


def mix(a, b, t):
    return a + (b-a)*t


def exposure(f, singles, phase=0):
    if f in singles:
        return f
    return max(0, f - ((f-phase) % 2))


def sample(keys, frame):
    if frame <= keys[0][0]:
        return keys[0][1:]
    for left, right in zip(keys, keys[1:]):
        if frame <= right[0]:
            t = (frame-left[0]) / (right[0]-left[0])
            return tuple(mix(a, b, t) for a, b in zip(left[1:], right[1:]))
    return keys[-1][1:]


# Hip x,y; shoulder x,y; dip of the chin, and secondary cloth lift.
K_BODY = [
    (0,350,463,368,329,0,2), (8,343,468,363,335,4,0),
    (15,321,488,326,365,9,-3), (16,324,486,338,358,5,-3),
    (20,342,477,382,333,-2,-9), (24,354,475,417,344,0,-14),
    (26,359,480,440,358,4,-17), (28,359,480,440,358,4,-20),
    (32,348,483,402,354,8,-13), (38,352,464,367,330,1,4),
    (48,350,463,368,329,0,3), (59,350,464,368,330,1,1)]
R_BODY = [
    (0,380,458,395,322,0,0), (13,380,457,394,321,-1,0),
    (18,379,457,391,322,1,2), (23,378,469,406,336,4,1),
    (26,372,474,426,345,6,-1), (28,372,474,426,345,6,-4),
    (32,354,477,384,346,8,-9), (38,380,459,394,323,2,-2),
    (46,380,458,395,322,0,3), (59,380,458,395,322,0,0)]

# Blade root and tip. Both actors are designed facing right in their own cel.
K_BLADE = [
    (0,448,395,552,233), (8,437,398,497,218), (15,393,345,244,211),
    (16,397,330,238,215), (20,455,304,467,114), (23,503,323,585,151),
    (24,515,339,629,188), (25,522,346,654,192), (26,525,394,708,263),
    (28,525,394,708,263), (30,517,382,660,238), (33,481,349,547,173),
    (38,448,395,552,233), (46,445,397,545,232), (59,448,395,552,233)]
R_BLADE = [
    (0,478,407,602,264), (14,478,407,602,264), (19,483,400,617,263),
    (24,495,391,659,284), (25,503,390,676,288), (26,512,390,687,292),
    (28,512,390,687,292), (32,484,369,622,229), (38,478,407,602,264),
    (48,478,406,602,263), (59,478,407,602,264)]

K_B = [(26,525,394,708,263),(27,521,388,696,254),(28,518,383,683,244),
       (30,505,374,640,226)]
R_B = [(26,512,390,687,292),(27,509,386,682,282),(28,503,382,668,273),
       (30,492,375,643,253)]


def blade_polar(drawing):
    x,y,tx,ty=drawing
    return x,y,atan2(ty-y,tx-x),hypot(tx-x,ty-y)


def blade_keys(drawings,frame):
    # Unwrap authored angles so the existing root and angle drawings can be
    # exposed independently of the projected length of the rigid prop.
    keys=[]
    previous=None
    for time,*drawing in drawings:
        x,y,angle,length=blade_polar(drawing)
        if previous is not None:
            angle=previous+(angle-previous+pi)%(2*pi)-pi
        keys.append((time,x,y,angle,length))
        previous=angle
    return sample(keys,frame)


def blade_endpoints(x,y,angle,length):
    return x,y,x+length*cos(angle),y+length*sin(angle)


def keyed(original, substitution):
    return [k for k in original if k[0]<26] + substitution + [k for k in original if k[0]>30]


def pose(who, frame, variant):
    k = who == 'kaze'
    f = max(0, min(59, int(frame)))
    if variant.lower() == 'settle':
        hip,shoulder,chin,lift,base,tip,far,near = pose(who,59,'A')
        end = min(23,f)
        if end == 0:
            return hip,shoulder,chin,lift,base,tip,far,near
        breath = sample([(0,0),(4,0),(10,1.6),(18,3),(23,2.8)] if k else
                        [(0,0),(8,0),(13,1),(19,4),(23,4.2)],end)[0]
        angle = sample([(0,0),(3,0),(10,4),(17,9),(23,10)] if k else
                       [(0,0),(8,0),(15,2),(20,5),(23,6)],end)[0]*pi/180
        cloth = sample([(0,0),(10,0),(16,2.2),(20,3.5),(23,3)] if k else
                       [(0,0),(14,0),(19,1.5),(23,3)],end)[0]
        dx,dy=tip[0]-base[0],tip[1]-base[1]
        new_base=(base[0]-breath*.5,base[1]+breath)
        lower_tip=(new_base[0]+dx*cos(angle)-dy*sin(angle),
                   new_base[1]+dx*sin(angle)+dy*cos(angle))
        return hip,(shoulder[0]-breath*.4,shoulder[1]+breath),chin,lift+cloth,new_base,lower_tip,far,near
    dash = variant.lower() == 'dash' and k
    if dash:
        # Separate authored contacts, passes and pushes. The cut ends on the next guard.
        cycle = f % 14
        run = max(0., min(1., (27-f)/7))
        a, b, c, d, chin, cloth = K_BODY[0][1:]
        bob = 3*cos(cycle*2*pi/14)
        body = (a+14*run,b+(4+bob)*run,c+39*run,d+(15+bob)*run,chin+6*run,cloth-25*run)
        # The lowered running blade stays outside the forward hip and rotates
        # through screen-right clear space as the actor settles into guard.
        running_blade=blade_endpoints(450,402,66*pi/180,hypot(181,37))
        polar=blade_keys([(20,*running_blade),
                          (27,*K_BLADE[0][1:])],f)
        blade=blade_endpoints(*polar)
    else:
        body_t = exposure(f, range(15,33), 0 if k else 1)
        if variant.upper() == 'B' and 27 <= f <= 31:
            body_t = min(32, f+2)
        body = sample(K_BODY if k else R_BODY, body_t)
        keys = K_BLADE if k else R_BLADE
        if variant.upper() == 'B':
            keys = keyed(keys, K_B if k else R_B)
        blade_frame = exposure(f, range(15,34), 0 if k else 1)
        bx,by,angle,_=blade_keys(keys,blade_frame)
        guard_len=blade_polar(keys[0][1:])[3]
        contact_len=blade_keys(keys,26)[3]
        length=sample([(0,guard_len),(8,guard_len),(16,198 if k else 191),
                       (20,204 if k else 193),(26,contact_len),(28,contact_len),
                       (33,205 if k else 195),(38,guard_len),(59,guard_len)],blade_frame)[0]

        # Reach into the bind along the spine of the drawn blade. This preserves
        # the intersection itself while leaving the near shoulder free to turn.
        reach = sample([(0,0),(20,0),(24,8),(26,35 if k else 28),
                        (28,35 if k else 28),(32,7),(38,0),(59,0)], f)[0]
        bx+=reach*cos(angle)
        by+=reach*sin(angle)
        blade=blade_endpoints(bx,by,angle,length)
    hipx, hipy, sx, sy, chin, lift = body
    far = (272,576) if k else (306,576)
    near = (456,585) if k else (481,585)
    if dash:
        # Each forward foot plants briefly at the floor while the rear foot folds.
        walk = [(0,302,548,460,585),(3,322,517,407,585),(6,383,526,330,580),
                (8,450,574,300,549),(10,409,576,321,518),(13,334,576,410,534),
                (14,302,548,460,585)]
        legs = sample(walk, cycle)
        far = tuple(mix(v,r,run) for v,r in zip(far,legs[:2]))
        near = tuple(mix(v,r,run) for v,r in zip(near,legs[2:]))
    if not dash:
        # Cloth has an exposure sheet independent of the body hold at contact.
        _,_,_,_,_,lift = sample(K_BODY if k else R_BODY, exposure(f, range(26,33),1 if k else 0))
    return (hipx,hipy), (sx,sy), chin, lift, (blade[0],blade[1]), (blade[2],blade[3]), far, near


def normal(a,b):
    x,y=b[0]-a[0],b[1]-a[1]
    length=max(0.01,hypot(x,y))
    return x/length,y/length


def off(p, direction, dist):
    return p[0]+direction[0]*dist,p[1]+direction[1]*dist


def world(who,p):
    return [round(p[0] if who=='kaze' else 1280-p[0],2),round(p[1],2)]


def anchors(frame, variant='A'):
    out={}
    for who in ('kaze','kurogane'):
        h,s,c,l,base,tip,far,near=pose(who,frame,variant)
        out[who+'_blade']=[world(who,base),world(who,tip)]
        out[who+'_foot']=world(who,(near[0],near[1]+10))
        out[who+'_rear_foot']=world(who,(far[0],far[1]+10))
        out[who+'_shoulder']=world(who,s)
        out[who+'_hand']=world(who,off(base,normal(base,tip),-17))
    return out


def limb(a,b,w1,w2,fill,shade,ink):
    u=normal(a,b)
    v=-u[1],u[0]
    aa,ab=off(a,v,w1),off(a,v,-w1)
    ba,bb=off(b,v,w2),off(b,v,-w2)
    return group([poly([aa,ba,bb,ab],fill,ink,2.8),
                  poly([ab,bb,off(b,v,-w2*.36),off(a,v,-w1*.07)],shade)])


def elbow(a,b,len1,len2,side):
    dx,dy=normal(a,b)
    d=max(1,hypot(b[0]-a[0],b[1]-a[1]))
    reach=min(d,len1+len2-0.01)
    along=(reach*reach+len1*len1-len2*len2)/(2*reach)
    high=sqrt(max(0,len1*len1-along*along))*side
    return a[0]+dx*along-dy*high,a[1]+dy*along+dx*high


def boot(ankle,k,back):
    color=('#343f45' if back else '#485458') if k else ('#352c31' if back else '#50444a')
    return at(*ankle,[
        path('M-11 -19 L9 -17 Q10 -7 17 -5 L28 -2 Q32 1 31 6 L24 9 L-15 10 Q-20 8 -16 0Z',color,INK,2.8),
        path('M-15 3 Q4 6 11 3 L30 2 L31 6 L24 9 L-15 10Z','#20242d'),
        path('M3 -13 l9 2 4 6 -10 -1Z','#88a6a3' if k else '#ba956b'),
        path('M6 -9 l7 1 M10 -5 l6 1','none','#30343b',1.3)])


def leg(h,ankle,k,back):
    col=('#31575e' if back else '#427078') if k else ('#323039' if back else '#453e46')
    shade=('#243e47' if back else '#2c4b56') if k else '#302b33'
    knee=elbow(h,ankle,74 if k else 78,70 if k else 76,-1)
    x,y=knee
    return group([
        limb(h,knee,20 if k else 25,18 if k else 22,col,shade,INK),
        limb(knee,ankle,18 if k else 21,9 if k else 12,col,shade,INK),
        poly([(x-17,y-8),(x+5,y-19),(x+19,y-6),(x+11,y+7),(x-11,y+11)],col),
        line([(x-13,y+8),(x+7,y),(x+12,y-8)],shade,2),
        shin(knee,ankle,k,back),boot(ankle,k,back)])


def shin(knee,ankle,k,back):
    d=normal(knee,ankle)
    angle=degrees(atan2(d[1],d[0]))-90
    length=hypot(knee[0]-ankle[0],knee[1]-ankle[1])
    return at(*knee,[
        path('M-13 12 L1 7 L13 13 L8 45 L3 53 L-7 50Z',
             ('#758c89' if k else '#665758') if not back else ('#49666a' if k else '#484048'),INK,2),
        path('M-8 16 L1 12 L-1 39 L-5 46Z','#b1c6b5' if k else '#998174'),
        path('M-12 22 l23 -3 M-10 34 l20 -3','none','#273a40' if k else '#382e35',3),
    ],f'rotate({n(angle)}) scale(1 {n(length/61)})')


def cape(hip,shoulder,lift,k):
    x,y=hip
    sx,sy=shoulder
    if not k:
        return at(sx,sy,[
            path(f'M0 -11 Q-30 -28 -56 1 Q-76 {n(15+lift)} -109 {n(4+lift*1.3)} Q-93 {n(24+lift)} -69 {n(23+lift)} Q-45 22 -17 10 L2 5Z','#933c41',IRON_INK,3),
            path(f'M-18 -7 Q-51 0 -64 {n(12+lift)} Q-78 {n(18+lift)} -97 {n(11+lift)} Q-73 {n(26+lift)} -52 13Z','#cc6550'),
            path(f'M-1 0 Q-28 13 -48 38 Q-64 {n(57+lift)} -81 {n(54+lift)} L-73 {n(45+lift)} Q-71 31 -46 12 L-16 -2Z','#702e38',IRON_INK,2.6)])
    return group([
        path(f'M{pt((sx-22,sy+5))} Q{pt((sx-39,sy+43))} {pt((x-40,y-21))} Q{pt((x-69,y+12+lift))} {pt((x-114,y+29+lift))} L{pt((x-99,y+45+lift))} L{pt((x-105,y+56+lift))} Q{pt((x-59,y+55+lift))} {pt((x-20,y+30))} L{pt((x+8,y-24))}Z','#356c72',BLUE_INK,3),
        poly([(x-110,y+32+lift),(x-80,y+24+lift),(x-45,y+9),(x-60,y+27+lift),(x-99,y+45+lift)],'#6faaa7'),
        line([(x-99,y+48+lift),(x-79,y+44+lift),(x-53,y+31+lift)],'#d1d6b4',2),
        path(f'M{pt((x-22,y-17))} Q{pt((x+25,y+5))} {pt((x+11,y+63))} L{pt((x-2,y+54))} L{pt((x-22,y+64))} L{pt((x-32,y+28))}Z','#497d80',BLUE_INK,2.8),
        line([(x-24,y+40),(x-17,y+53),(x+4,y+46)],'#b1c1a2',2)])



def skirt(hip,lift,k):
    x,y=hip
    if k:
        # Pleated hakama and the distinct light-facing outer leaf of the haori.
        return at(x,y,[
            path('M-24 -12 Q-40 3 -46 21 L-48 37 L-63 59 Q-46 63 -31 55 L-18 59 Q-4 41 4 21 Q12 33 21 44 L33 51 L54 41 Q45 22 25 2 L10 -13Z','#315b65',BLUE_INK,2.6),
            path('M-11 -5 C-16 14 -28 42 -44 57 Q-38 53 -30 53 Q-13 32 -7 7Z','#233e4d'),
            path('M-1 1 Q10 21 17 27 L32 43 L46 38 Q25 26 14 12Z','#507c7d'),
            path(f'M-24 -19 Q-28 4 -42 21 Q-65 {n(49+lift*.4)} -86 {n(64+lift*.7)} Q-60 {n(60+lift*.7)} -47 {n(67+lift*.6)} Q-26 50 -10 23 L-5 -10Z','#74a39c',BLUE_INK,2.7),
            path(f'M-23 -9 Q-24 19 -40 37 Q-59 {n(57+lift*.5)} -76 {n(58+lift*.6)} Q-52 {n(64+lift*.6)} -44 55 Q-19 32 -14 2Z','#4a777b'),
            path('M-47 41 Q-57 50 -60 51 Q-49 50 -46 47 Q-38 36 -33 37 Q-40 37 -44 43 Q-46 47 -39 44 Q-44 50 -51 51 Q-45 48 -45 45Z','#c8d4b8'),
            path('M-38 29 Q-33 23 -28 24 Q-34 25 -35 30 Q-36 34 -29 31 Q-33 36 -39 35 Q-41 34 -38 29Z','#c2d4ba'),
            path('M-34 27 Q-22 13 -20 1 Q-20 19 -34 27Z','#b8c9ad')])
    return at(x,y,[
        path('M-25 -18 Q-38 -2 -55 18 L-61 33 Q-38 43 -15 48 L-4 39 L4 49 L28 43 L42 29 L38 18 Q20 -2 17 -13Z','#37343e',IRON_INK,2.7),
        path('M-25 -6 Q-31 11 -49 29 Q-34 24 -18 4 L-31 30 L-14 40 Q-4 26 -2 7Z','#514a54'),
        path('M-29 -6 L-17 -3 L-25 11 L-35 27 L-55 22Z M-12 -1 L3 0 L1 28 L-17 36 L-22 27Z M11 0 L22 -6 L37 18 L25 29Z','#5d535a',IRON_INK,2),
        path('M-45 14 l13 4 M-48 19 l12 4 M-16 16 l14 -4 M-18 22 l16 -4 M19 9 l9 -5 M22 14 l9 -5','none','#967d68',1.6)])


def contact_shadow(far,near):
    parts=[]
    for p,ground in [(far,586),(near,595)]:
        gap=max(0,ground-(p[1]+10))
        parts.append(f'<ellipse cx="{n(p[0]+5)}" cy="{ground}" rx="{n(27+gap*.17)}" ry="3.5" fill="#122831" opacity="{n(.59/(1+gap*.052))}"/>')
        if gap<2:
            parts.append(f'<ellipse cx="{n(p[0]+4)}" cy="{n(ground-.1)}" rx="21" ry="1.7" fill="#111c26" opacity=".77"/>')
    return ''.join(parts)

def torso(hip,s,k):
    # Fit the costumed torso in a shoulder-to-belt coordinate system.
    dx,dy=hip[0]-s[0],hip[1]-s[1]
    a=degrees(atan2(-dx,dy))
    scale=hypot(dx,dy)/132
    if k:
        pieces=[
            path('M-23 1 Q-11 -14 10 -7 L27 1 L31 32 L22 61 L15 101 L26 135 L11 143 L-23 136 L-28 107 L-30 57 L-38 16Z','#6a9c98',BLUE_INK,3.4),
            path('M-32 9 Q-42 32 -31 61 Q-25 74 -26 96 Q-12 83 -6 62 Q-19 73 -20 64 Q-29 43 -18 23Z','#3d7077'),
            path('M-23 2 L-10 -4 Q-9 15 7 29 L20 47 L10 89 L-5 111 L-17 88 L-31 48Z','#467a7c'),
            path('M-18 -8 L-8 -9 L15 19 L26 13 L24 31 L12 49 L-13 16Z','#c9ceaf',BLUE_INK,1.8),
            path('M15 17 L24 -1 L33 5 L21 33 L11 48 L7 37Z','#e4dfbb',BLUE_INK,1.8),
            path('M24 36 Q11 61 -6 76 Q2 65 8 47 L16 39Z','#305b64'),
            path('M-24 52 Q-12 62 -2 58 Q-11 66 -23 60Z M-21 71 Q-8 79 2 73 Q-11 83 -20 78Z','#9eb2a3'),
            path('M-27 65 L-7 79 L-21 77 L-17 90 L7 97 L-23 95Z','#39636b'),
            path('M-25 100 Q-2 109 19 101 L21 115 Q1 124 -25 116Z','#293d46',BLUE_INK,2.4),
            path('M-22 105 Q-1 111 18 105 M-23 113 Q-7 117 5 115','none','#baac78',1.8),
            path('M5 109 L14 105 L21 110 L15 119 L6 117Z','#c4b589',BLUE_INK,1.8),
            path('M-22 119 L-7 123 L-18 139 L-26 135Z','#477479'),
            path('M-15 35 Q-4 31 0 34 Q-8 35 -9 41 Q-10 45 -3 45 Q-18 50 -16 42 Q-16 38 -12 37 M-24 46 Q-21 54 -8 52 Q-15 56 -23 54','none','#c9d5b6',1.8)]
    else:
        pieces=[
            path('M-35 5 L-18 -9 L17 -11 L39 2 L46 30 L33 77 L24 110 L32 139 L2 154 L-30 141 L-33 111 L-43 75 L-49 25Z','#45414a',IRON_INK,3.5),
            path('M-39 11 Q-13 20 4 18 L39 5 L44 17 Q7 32 -12 30 L-38 22Z','#75707a',IRON_INK,1.6),
            path('M-38 16 L-19 4 L-7 10 L-11 107 L-28 112 L-42 66Z','#313039'),
            path('M-29 -9 Q-7 -18 17 -11 L33 -1 L24 12 Q-7 21 -32 6Z','#a34643',IRON_INK,3.0),
            path('M-23 -6 Q0 0 23 -3 L16 3 Q1 10 -18 5Z','#cf6951'),
        ]
        for i in range(3):
            y=16+25*i
            pieces+= [at(0,y,[
                path('M-31 0 L-14 -4 L10 1 L32 -4 L37 4 L31 22 L8 28 L-19 22 L-34 14Z','#5b5359',IRON_INK,2.4),
                path('M-29 1 L-14 -2 L9 3 L31 -2 L29 3 L9 10 L-16 3 L-29 6Z','#a58e78'),
                path('M10 11 L31 5 L28 17 L8 23Z','#746467'),
                path('M-24 9 l1 5 M-17 11 l1 5 M21 10 l-1 4 M26 8 l-1 4','none','#302a31',2),
                circle(-26,6,1.8,'#d3ac70'),circle(25,4,1.8,'#d3ac70')])]
        pieces += [
            path('M-30 98 Q-6 109 27 99 L28 113 Q-4 127 -30 112Z','#342b32',IRON_INK,2.5),
            path('M-2 106 l12 -2 4 7 -6 6 -13 -2Z','#c09966',IRON_INK,2),
            path('M-29 118 l15 4 -2 27 -25 -7 4 -13Z M-8 124 l18 -1 6 26 -22 7Z M18 121 l12 -5 13 22 -18 9Z','#514850',IRON_INK,2.5),
            path('M-32 129 l13 4 M-35 136 l14 4 M-3 135 l13 -2 M-2 143 l14 -3 M24 129 l10 -6 M27 135 l10 -6','none','#aa8b6d',1.7)]
    return at(*s,pieces,f'rotate({n(a)}) scale({1.09 if k else 1.17} {n(scale)})')


def neck(s,chin,k):
    x,y=s
    skin='#c89d82' if k else '#b78b7c'
    return group([poly([(x-13,y-31+chin),(x+15,y-37+chin),(x+14,y-13),(x+22,y-6),
                        (x+10,y+9),(x-15,y-5)],skin,INK,2.4),
                  poly([(x-13,y-30+chin),(x+14,y-34+chin),(x+13,y-24+chin),
                        (x-2,y-15),(x-12,y-10)],'#966d61' if k else '#855e59')])


def sleeve(a,b,k,back,lift):
    d=normal(a,b)
    ang=degrees(atan2(d[1],d[0]))
    length=hypot(b[0]-a[0],b[1]-a[1])
    if k:
        body='#719e97' if not back else '#47787a'
        parts=[
            path('M-9 -14 Q-2 -24 13 -22 L58 -16 L62 -6 L70 12 L55 30 L43 26 L33 40 L13 20 L1 19Z',body,BLUE_INK,3),
            path('M7 6 Q24 11 40 10 L61 7 L65 20 Q60 29 65 40 L47 35 Q39 43 29 45 Q19 31 10 24Z','#508488',BLUE_INK,2.3),
            path('M28 43 Q37 25 53 21 L47 34Z','#2f5b66'),
            path('M40 36 Q49 25 56 27 Q49 28 48 32 Q49 34 56 32 Q48 38 45 36 L49 30Z','#bfd0b5'),
            path('M4 2 L36 14 L51 9 L43 23 L33 33 L14 16Z','#3b6f75'),
            path('M10 -20 L23 -18 L51 -14 L46 -9 L17 -13Z','#a2beb1'),
            path('M49 -13 L55 -15 L64 7 L59 13Z','#c7cfb1',BLUE_INK,1.5),
            path('M17 0 Q32 -4 36 2 Q29 0 25 5 Q23 11 35 8 M16 8 Q20 16 32 13','none','#ced6b8',1.7),
            path(f'M36 21 L49 17 L63 {n(32+lift*.23)} L50 27 L42 31Z','#467b7d',BLUE_INK,1.6)]
    else:
        parts=[
            path('M-12 -17 L-2 -25 L19 -26 L47 -18 L61 -5 L57 14 L41 24 L16 21 L1 14Z','#4f4852',IRON_INK,3),
            path('M-11 4 Q5 15 26 17 L42 22 L30 26 L13 23Z','#36333e'),
            path('M-8 -15 L1 -21 L17 -22 L44 -15 L52 -8 L34 -10 L14 -15Z','#ba9772'),
            path('M-9 -4 L11 -11 L37 -5 L55 4 L52 13 L34 5 L13 0 L-5 7Z','#726469',IRON_INK,1.7),
            path('M-5 8 L12 3 L37 9 L49 16 L42 22 L15 15 L0 19Z','#544b55',IRON_INK,1.6),
            circle(8,-15,2.2,'#d6b378'),circle(42,-6,2.1,'#d6b378')]
    return at(*a,parts,f'rotate({n(ang)}) scale({n(length/58)} {1.1 if k else 1.16})')


def shoulder_guard(s,el):
    # The overlapping lamellae hang from their top ties as the upper arm swings.
    x,y=s
    dx,dy=normal(s,el)
    return at(x+5*dx,y+6*dy,[
        path('M-26 -13 Q-18 -25 -5 -25 Q13 -24 23 -11 L27 0 Q5 0 -8 5 L-28 3Z','#5c535b',IRON_INK,2.6),
        path('M-27 -13 Q-18 -25 -2 -24 Q-11 -22 -18 -16 L-23 -7Z','#c3a582'),
        path('M-27 -3 Q-7 -8 22 -11 L26 -5 Q8 -3 -7 2 L-28 7Z','#8a7878',IRON_INK,1.4),
        path('M-27 5 Q0 -2 25 -4 L26 2 Q3 6 -9 11 L-27 13Z','#63555d',IRON_INK,1.3),
        path('M-22 6 l2 4 M-17 5 l2 4 M13 -1 l2 4 M18 -2 l2 4','none','#d2a978',1.3),
        circle(-7,-13,2.8,'#b99570'),circle(11,-14,2.1,'#d8b982')],f'rotate({n(degrees(atan2(dy,dx))*.28-9)})')


def bracer(a,b,k,back):
    color=('#47777a' if not back else '#385c64') if k else '#61555c'
    ang=degrees(atan2(b[1]-a[1],b[0]-a[0]))
    return at(*a,[
        path('M-3 -11 L10 -14 L49 -8 L53 -2 L50 8 L16 13 L-3 9Z',color,INK,2.5),
        path('M5 -9 L13 -11 L48 -6 L43 -2 L11 -3Z','#a8bcb0' if k else '#b39779'),
        path('M5 1 L20 2 L47 -2 L47 5 L14 9Z','#36545c' if k else '#403840'),
        path('M24 -8 l4 14 M33 -8 l4 12','none','#c3b28a' if k else '#373037',2),
    ],f'rotate({n(ang)}) scale({n(hypot(b[0]-a[0],b[1]-a[1])/52)} 1)')


def sword(base,tip,k):
    angle=degrees(atan2(tip[1]-base[1],tip[0]-base[0]))
    length=hypot(tip[0]-base[0],tip[1]-base[1])
    w=6 if k else 9
    pieces=[
        path(f'M0 {-w} Q{n(length*.50)} {n(-w*1.6)} {n(length*.83)} {n(-w*.95)} L{n(length)} 0 L{n(length*.86)} {n(w*.9)} Q{n(length*.46)} {n(w*.3)} 0 {n(w*.85)}Z',
             '#cce0d4' if k else '#b7b5b1',INK,2.1),
        path(f'M2 1 Q{n(length*.48)} {n(-w*.7)} {n(length*.84)} {n(-w*.45)} L{n(length)} 0 L{n(length*.85)} {n(w*.55)} L2 {n(w*.60)}Z','#809d9c' if k else '#7a7980'),
        line([(4,-w+1),(length*.49,-w*1.12),(length*.82,-w*.78)],'#f4f0d4',1.3),
        path('M-44 -4 L-3 -5 L-3 5 L-44 4Z','#384d52' if k else '#523a3b',INK,2),
        path('M-42 -5 l-5 1 -2 7 7 2 3 -2Z','#b9ac7c' if k else '#b0926d',INK,1.8),
        path('M-40 -3 l5 6 5 -6 5 6 5 -6 5 6 5 -6','none','#a1a995' if k else '#b68865',2),
        path('M-6 -12 l5 -3 5 2 -1 10 1 15 -6 2 -4 -4 2 -9Z','#b7aa79' if k else '#bc9161',INK,2.1)]
    return at(*base,pieces,f'rotate({n(angle)})')


def grip(p,ang,k,back=False):
    skin=('#c7997c' if back else '#e0b395') if k else ('#ac8073' if back else '#cda18a')
    return at(*p,[
        path('M-10 3 L-10 -3 Q-8 -10 -3 -11 L3 -9 L9 -6 Q12 -4 10 -1 L6 2 L5 7 Q2 11 -3 10 L-8 7Z',skin,INK,1.9),
        path('M-7 -6 Q-4 -6 -2 -2 L-1 2 M-4 -8 Q0 -7 2 -2 M0 -8 Q4 -7 5 -3','none','#845f55',1.15),
        path('M6 -4 Q1 -4 -2 1 Q-4 4 -1 5 L6 2 L9 -1Z',skin,'#926c5e',1.15),
        path('M-7 6 L-1 8 L4 5 L2 9 L-3 10Z','#a77b68')],f'rotate({n(ang)})')


def open_hand(w,k):
    return at(*w,[path('M8 -6 L1 -10 L-7 -13 Q-10 -13 -8 -10 L-3 -6 L-13 -7 Q-17 -7 -14 -4 L-6 -1 L-16 -2 Q-20 -2 -16 1 L-7 5 L-17 4 Q-19 5 -16 7 L-6 9 L0 7 L-6 13 Q-7 16 -3 15 L7 9 L12 3Z','#ce9d82',INK,1.9)])


def fighter(who, frame, variant='A'):
    if who not in ('kaze','kurogane'):
        raise ValueError(who)
    k=who=='kaze'
    hip,s,chin,lift,base,tip,far,near=pose(who,frame,variant)
    direction=normal(base,tip)
    grip1=off(base,direction,-15)
    grip2=off(base,direction,-36)
    x,y=s
    far_s=(x-14,y+8)
    near_s=(x+3 if k else x+9,y+9)
    arm_angle=degrees(atan2(direction[1],direction[0]))
    if k:
        target=(x-88+lift*1.3,y+76+lift*.8)
    else:
        target=grip2
    far_el=elbow(far_s,target,62,58,1)
    near_el=elbow(near_s,grip1,59 if k else 69,60 if k else 63,1)
    mirror='' if k else 'translate(1280 0) scale(-1 1)'
    lower=group([
        contact_shadow(far,near),leg((hip[0]-13,hip[1]+1),far,k,True),
        leg((hip[0]+9,hip[1]+2),near,k,False),
        cape(hip,s,lift,k),skirt(hip,lift,k),
        sleeve(far_s,far_el,k,True,lift),bracer(far_el,target,k,True),
        open_hand(target,k) if k else '',
        neck(s,chin,k),torso(hip,s,k)],mirror)
    head_x=x+(6 if k else 1)
    head_y=y-8+chin
    lean=(s[0]-hip[0])*.13
    acting_frame = 59 if variant.lower() == 'settle' else frame
    face = head(who,world(who,(head_x,head_y))[0],head_y,
                scale=.64 if k else .69,
                aim=max(-1,min(1,(acting_frame-17)/12)),resolve=min(1,max(0,(acting_frame-11)/12)),
                tilt=lean if k else -lean,wind=.6-lift*.032)
    upper=group([sleeve(near_s,near_el,k,False,lift),shoulder_guard(near_s,near_el) if not k else '',bracer(near_el,grip1,k,False),
                 sword(base,tip,k),grip(grip2,arm_angle,k,True) if not k else '',
                 grip(grip1,arm_angle,k)],mirror)
    return f'<g data-actor="{who}">{lower}{face}{upper}</g>'


def duel(frame, variant='A', fx=False):
    actors=fighter('kurogane',frame,variant)+fighter('kaze',frame,variant)
    if fx and frame in (26,27):
        a=anchors(frame,variant)
        (x,y),(u,v)=a['kaze_blade']
        (p,q),(r,s)=a['kurogane_blade']
        cross=(u-x)*(s-q)-(v-y)*(r-p)
        t=((p-x)*(s-q)-(q-y)*(r-p))/cross
        cx,cy=x+t*(u-x),y+t*(v-y)
        actors+=at(cx,cy,[path('M-19 -16 l13 10 M7 4 l13 5 M3 -9 l5 -12','none','#f2dba3',1.7)])
    return actors
