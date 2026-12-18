import sys,random,time
import numpy as np
import cv2
from PyQt6.QtCore import QObject,pyqtSignal
import action

class Worker(QObject):
    finished = pyqtSignal(int)
    progress = pyqtSignal(str,int)
    start_task = pyqtSignal(int, int)  # Signal to start task with parameters

    #六道之门：副本→式神映射（界面两个下拉联动用，顺序即显示顺序）
    LIUDAO_MAP = {
        '月之海': ['酒吞童子', '椒图', '凤凰火'],
        '真言塔': ['荒川之主', '骨女', '狸猫'],
        '孔雀国': ['小鹿男', '妖狐', '觉'],
        '净佛刹': ['茨木童子', '雪女', '河童'],
        '错季森': ['青行灯', '姑获鸟', '三尾狐'],
        '香行域': ['大天狗', '白狼', '萤草'],
    }
    #六道脚本注册表：(副本, 式神) -> Worker方法名。
    #每个组合的打法都不同，逐个实现：写好一个脚本方法(如 def liudao_yuezhihai_jiutun)，
    #在这里登记一行即可启用；未登记/方法不存在的组合运行时会提示"脚本未完成"。
    #例如将来做好了月之海·酒吞童子：
    # LIUDAO_SCRIPTS = {('月之海', '酒吞童子'): 'liudao_yuezhihai_jiutun'}
    LIUDAO_SCRIPTS = {}
    def __init__(self,thread_id=None,index=None,cishu_max=None,load_images=True):
        super().__init__()
        self.game_name='yys'
        self.thread_id = thread_id
        # DO NOT connect signal here - will be connected after moveToThread()
        #设置默认功能和次数
        self.func=[{'description':'0 屏幕截图并保存','func_name':0,'count_default':'inf'},\
        {'description':'1 结界突破','func_name':self.tupo,'count_default':'inf'},\
        {'description':'2 御魂(司机)','func_name':self.yuhun,'count_default':200},\
        {'description':'3 御魂(打手)','func_name':self.yuhun2,'count_default':'inf'},\
        {'description':'4 御魂/御灵/契灵探查(单刷)','func_name':self.yuhundanren,'count_default':200},\
        {'description':'5 探索(司机)','func_name':self.gouliang,'count_default':30},\
        {'description':'6 探索(打手)','func_name':self.gouliang2,'count_default':'inf'},\
        {'description':'7 探索(单刷)','func_name':self.gouliang3,'count_default':30},\
        {'description':'8 百鬼夜行','func_name':self.baigui,'count_default':200},\
        {'description':'9 自动斗技','func_name':self.douji,'count_default':30},\
        {'description':'10 当前活动','func_name':self.huodong,'count_default':200},\
        {'description':'11 厕纸抽卡','func_name':self.chouka,'count_default':'inf'},\
        {'description':'12 秘境召唤','func_name':self.mijing,'count_default':'inf'},\
        {'description':'13 妖气封印/秘闻','func_name':self.yaoqi,'count_default':10},\
        {'description':'14 契灵boss（单刷）','func_name':self.qilingdanren,'count_default':200},\
        {'description':'15 绘卷（探索+结界突破循环）','func_name':self.huijuan,'count_default':25,'loop_default':'inf'},\
        {'description':'16 六道','func_name':self.liudao,'count_default':20,'need_liudao':True}]
        #功能序号
        self.index=index
        self.cishu_max=cishu_max
        #功能15绘卷专用：循环轮数上限(探索N次+突破1次=1轮)。None=不限循环
        self.hj_loop_max=None
        #功能16六道专用：副本/式神选择（界面下拉传入，默认月之海第一个式神）
        self.liudao_fuben='月之海'
        self.liudao_shishen=self.LIUDAO_MAP['月之海'][0]
        self.isRunning=False
        #读取文件
        self.imgs = action.load_imgs(self.game_name)
        #「点击屏幕继续」文字有淡入淡出动画，降低阈值避免闪烁帧漏检导致反应变慢
        if 'hddianji' in self.imgs:
            self.imgs['hddianji'][1] = 0.90
        #契灵boss模板：真实截帧验证命中0.87~1.0，阈值0.85兼顾准确与抗动画干扰
        for ql_name in ['qiling_tiaozhan', 'qiling_shibai', 'qiling_fangqi',
                        'qiling_jixu', 'qiling_speed', 'qiling_zhijing',
                        'qiling_battlefail']:
            if ql_name in self.imgs:
                self.imgs[ql_name][1] = 0.85
        #契灵之境标题与主界面有部分相似，单独提高阈值避免误判
        if 'qiling_zhijing' in self.imgs:
            self.imgs['qiling_zhijing'][1] = 0.93
        #绘卷(15)模板：绘卷地图面板/入口/章节按钮区分度好，阈值0.90
        for hj_name in ['hj_tansuo_entry', 'hj_tupo_entry', 'hj_map_panel',
                        'hj_tupo_x', 'hj_chapter_tansuo', 'hj_quan0', 'hj_chapter28',
                        'hj_panel_toggle', 'hj_quan0_d']:
            if hj_name in self.imgs:
                self.imgs[hj_name][1] = 0.90
        #po=结界卡「破」角标：全破判定用，阈值0.82(不同卡位角标得分0.85~1.0)
        if 'po' in self.imgs:
            self.imgs['po'][1] = 0.82
        #po_fail=结界卡「失败过」金色箭头绶带标：失败对手跳过用，
        #实测失败槽位0.79~1.0(个别角度/遮挡帧仅0.79)，非失败槽位≤0.57，
        #阈值0.75：覆盖0.79的弱帧又不误报(实测0.80会漏检导致把失败对手当新对手打)
        if 'po_fail' in self.imgs:
            self.imgs['po_fail'][1] = 0.75
        #dianjijixu=「点击屏幕继续」：战败结算页的文字是暗色样式，实测仅0.945，
        #阈值放宽到0.90(胜利结算/宝箱层正常帧0.98+，不会误命中)
        if 'dianjijixu' in self.imgs:
            self.imgs['dianjijixu'][1] = 0.90

    def execute_task(self, index, cishu_max):
        """Slot that receives the start signal with parameters"""
        self.run(index, cishu_max)
    
    def run(self,index=None,cishu_max=None):
        #self.progress.emit('Thread is '+str(self.thread_id),self.thread_id)
        #self.progress.emit('Call function index '+str(self.index)+' with max count of '+str(self.cishu_max),self.thread_id)
        self.index=index
        if cishu_max < 0:
            cishu_max = float('inf')
        self.cishu_max=cishu_max
        try:
            if self.index in range(len(self.func)):
                command=self.func[self.index]['func_name']
                command()
        except Exception as error:
            self.message_output(f'脚本运行异常：{error}')
        finally:
            self.isRunning=False
            self.finished.emit(self.thread_id)
    
    def message_output(self,msg):
        self.progress.emit(msg,self.thread_id)
    
    #暂停并支持提前停止
    def sleep_fast(self,t=0):
        #return value indicates interrupt happens
        for t_count in range(round(t/0.1)):
            if not self.isRunning:
                return True
            time.sleep(0.1)
        return False

    #契灵脚本：多尺度模板匹配，兼容窗体/分辨率变化
    #以 1136x640 为模板基准，把当前画面缩放回基准再匹配，坐标换算回实际画面
    QL_BASE_W = 1136
    QL_BASE_H = 640

    def ql_locate(self, screen, name, threshold=None):
        """返回 [(x,y),...] 为实际画面坐标；找不到返回 []"""
        want = self.imgs[name]
        img = want[0]
        if threshold is None:
            threshold = want[1]
        h0, w0 = screen.shape[:2]
        #计算缩放比例：把实际画面缩到基准尺寸
        sx = self.QL_BASE_W / w0
        sy = self.QL_BASE_H / h0
        if abs(sx - 1.0) < 0.01 and abs(sy - 1.0) < 0.01:
            base = screen
        else:
            import cv2
            base = cv2.resize(screen, (self.QL_BASE_W, self.QL_BASE_H), interpolation=cv2.INTER_AREA)
        pts = action.locate(base, [img, threshold, name], 0)
        #坐标换算回实际画面
        out = []
        for (x, y) in pts:
            out.append([int(round(x / sx)), int(round(y / sy))])
        return out

    ####################################################
    #以下是脚本功能代码
    ####################################################
    #六道(16)：入口分发。每个(副本, 式神)组合打法不同，脚本在LIUDAO_SCRIPTS注册
    def liudao(self):
        fuben = getattr(self, 'liudao_fuben', '')
        shishen = getattr(self, 'liudao_shishen', '')
        self.message_output(f'六道：副本={fuben}，式神={shishen}')
        if fuben not in self.LIUDAO_MAP:
            self.message_output(f'未知的六道副本：{fuben}')
            return
        if shishen not in self.LIUDAO_MAP[fuben]:
            self.message_output(f'{fuben} 下没有式神 {shishen}')
            return
        handler_name = self.LIUDAO_SCRIPTS.get((fuben, shishen))
        handler = getattr(self, handler_name) if handler_name else None
        if handler is None:
            self.message_output(f'【{fuben}·{shishen}】的脚本未完成，正在加紧创造中，敬请期待！')
            return
        handler()

    #结节突破
    def tupo(self):
        last_click=''
        cishu = 0
        refresh=0
        liaotu=None
        while self.isRunning:   #直到取消，或者出错
            #if not isRunning:
            #    break
            #截屏
            #im = np.array(mss.mss().grab(monitor))
            #screen = cv2.cvtColor(im, cv2.COLOR_BGRA2BGR)
            screen=action.screenshot(self.thread_id)
            #cv2.imshow("Image", screen)
            #cv2.waitKey(0)

            #寮突破判断
            if liaotu==None:
                want = self.imgs['liaotupo']
                size = want[0].shape
                h, w , ___ = size
                pts = action.locate(screen,want,0)
                if not len(pts) == 0:
                    liaotu=True
                    self.message_output('寮突破')

                want = self.imgs['gerentupo']
                size = want[0].shape
                h, w , ___ = size
                pts = action.locate(screen,want,0)
                if not len(pts) == 0:
                    liaotu=False
                    self.message_output('个人突破')

            #避免寮突失败次数太多
            if liaotu:
                want = self.imgs['tuposhibai']
                size = want[0].shape
                h, w , ___ = size
                pts = action.locate(screen,want,0)
                if len(pts) >= 4:
                    self.message_output('寮突破失败次数：'+str(len(pts)))
                    self.message_output('向上滑')
                    action.swipe(pts[len(pts)-1],self.thread_id,0,-100)
                    self.sleep_fast(2)
                    continue
            
            #奖励
            for i in ['jujue','queding',\
                      'tuposhangxian','shibai','ying','jiangli','jixu',\
                      'jingong','jingong2','jingong3',\
                      'lingxunzhang','lingxunzhang2','lingxunzhang4',\
                      'shuaxin','zhunbei']:
                want=self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target=screen
                pts=action.locate(target,want,0)
                if not len(pts)==0:
                    #无次数，等待5分钟
                    if i == 'tuposhangxian':
                            self.message_output('进攻CD，暂停1分钟')
                            t=60
                            if self.sleep_fast(t): return
                            break
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    if refresh>6:
                        self.message_output('重复次数上限')
                        return
                    
                    t = random.randint(50,100) / 100
                    if i == 'shibai' and refresh==0:
                        if cishu>0:
                            cishu = cishu - 1
                        self.message_output('进攻总次数：'+str(cishu)+'/'+str(self.cishu_max))
                        t = random.randint(50,100) / 100
                    elif 'jingong' in i:
                        if refresh==0:
                            cishu=cishu+1
                        self.message_output('进攻总次数：'+str(cishu)+'/'+str(self.cishu_max))
                        t = random.randint(500,800) / 100
                    elif 'lingxunzhang' in i:
                        t = random.randint(100,200) / 100
                    self.message_output(i)
                    if cishu > self.cishu_max:
                        self.message_output('进攻次数上限: '+str(cishu)+'/'+str(self.cishu_max))
                        return
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    if self.sleep_fast(t): return
                    break


    #结界突破(绘卷15专用副本：从功能1的tupo复制修改，不侵入功能1原逻辑)
    def tupo_huijuan(self):
        huijuan_mode = True   #本函数为绘卷专用副本，恒为True(保留变量以复用gate结构)
        last_click=''
        cishu = 0
        refresh=0
        liaotu=None
        fb=0   #兜底交替计数：0点卡片，1点刷新，命中任何目标复位
        last_attacked=None   #最近一次进攻的对手卡位中心，失败后换下一个用

        def po_slots(fr):
            """9宫格破角标/失败标槽位检测(3列x334/629/924, 3行y117/237/357)。
            不用action.locate计数：其链式去重对网格布局跨行左跳会误滤。
            破=红「破」角标(已击破)；失败标=金色箭头绶带(进攻失败过，跳过用)。
            返回(slots列表9个True=已破, misses=未破且未失败的卡位中心,
            fails=失败过的卡位中心)"""
            res = cv2.matchTemplate(fr, self.imgs['po'][0], cv2.TM_CCOEFF_NORMED)
            ys_, xs_ = np.where(res >= self.imgs['po'][1])
            ms = []
            for bx, by in zip(xs_.tolist(), ys_.tolist()):
                if all(abs(bx-tx) > 45 or abs(by-ty) > 45 for tx, ty in ms):
                    ms.append((bx, by))
            has_fail = 'po_fail' in self.imgs
            if has_fail:
                fres = cv2.matchTemplate(fr, self.imgs['po_fail'][0], cv2.TM_CCOEFF_NORMED)
                fys, fxs = np.where(fres >= self.imgs['po_fail'][1])
                fm = []
                for bx, by in zip(fxs.tolist(), fys.tolist()):
                    if all(abs(bx-tx) > 45 or abs(by-ty) > 45 for tx, ty in fm):
                        fm.append((bx, by))
            slots = []
            misses = []
            fails = []
            for sy in (117, 237, 357):
                for sx in (334, 629, 924):
                    hit = any(abs(x-sx) <= 45 and abs(y-sy) <= 45 for x, y in ms)
                    slots.append(hit)
                    if not hit:
                        #角标在卡片右上角(基准左上334,117)，卡片中心≈(角标左上-79,+55)
                        center = (sx - 79, sy + 55)
                        if has_fail and any(abs(x-sx) <= 45 and abs(y-sy) <= 45 for x, y in fm):
                            fails.append(center)
                        else:
                            misses.append(center)
            return slots, misses, fails

        def quanbuzu_now(fr):
            """「结界挑战券不足」toast检测：亮卡片区上的深色横条。
            横幅带入场动画(位置/笔画随动画变化)且显示窗口短(约1.5s)，
            刚性模板不可靠(实测跨帧0.38)；改用区域暗像素计数：
            有横幅~10000，无横幅~1300，阈值4000。
            需同时确认右上X可见(仍在突破界面)：防止战斗加载等暗背景画面误报。
            另需参照区(y420-460 parchment条)保持明亮：toast只压一条横幅，
            其余画面仍是明亮的突破列表；而点进攻后的战斗转场幕布/进攻弹窗
            会把全屏压暗(实测参照区暗像素：正常1461 vs 转场/弹窗29668+)，
            用该条件排除转场帧误报(实测bug：券3/30点进攻后1秒被误判券为0)"""
            if fr is None or not hasattr(fr, 'shape'):
                return False
            if len(action.locate(fr.copy(), self.imgs['hj_tupo_x'], 0)) == 0:
                return False
            sy = fr.shape[0] / 640.0
            sx = fr.shape[1] / 1136.0
            #参照区明亮检查：全屏被压暗(战斗转场/弹窗)时直接返回否
            rg = cv2.cvtColor(fr[int(420*sy):int(460*sy), int(120*sx):int(980*sx)],
                              cv2.COLOR_BGR2GRAY)
            if int((rg < 100).sum()) > 10000:
                return False
            y1, y2, x1, x2 = int(170*sy), int(245*sy), int(380*sx), int(700*sx)
            g = cv2.cvtColor(fr[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
            return int((g < 60).sum()) > 4000
        while self.isRunning:   #直到取消，或者出错
            screen=action.screenshot(self.thread_id)

            #突破界面判定：「右上角X或刷新按钮任一可见」——刷新按钮倒计时样式
            #(如"刷新01:49")与shuaxin模板不匹配。券零判定不用数字显示：
            #10/30、20/30、30/30的第二位数字都是0，数字偏移校验会误判为0/30(实测1.000)，
            #改用「结界挑战券不足」弹窗判定——点进攻后出现该弹窗即代表券已为0。
            if huijuan_mode:
                #结算层/道具详情卡(「点击屏幕继续」)最优先点掉：突破胜利后的奖励展示
                #带勋章图标(jiangli满分1.0)会诱点出详情卡，且槽位检测会对着遮挡层盲点，
                #必须在券/槽位判定之前处理，否则永远轮不到点继续
                if 'dianjijixu' in self.imgs:
                    dp = action.locate(screen.copy(), self.imgs['dianjijixu'], 0)
                    if len(dp) > 0:
                        self.message_output('检测到「点击屏幕继续」，优先点掉结算层')
                        xy = action.cheat(dp[0], 80, 15)
                        action.touch(xy, self.thread_id)
                        if self.sleep_fast(0.8): return
                        continue
                hj_done = False
                #进攻弹窗是否开着：必须先于券检测判断——弹窗会整体压暗背景，
                #暗像素区在弹窗打开时高达~18000(阈值4000)，若在弹窗帧做券不足
                #检测必然误报成券为0并直接关掉突破(实测bug：点开对手弹窗即被关闭)
                tp_gate = (len(action.locate(screen.copy(), self.imgs['hj_tupo_x'], 0)) > 0 or
                           len(action.locate(screen.copy(), self.imgs['shuaxin'], 0)) > 0)
                popup_open = False
                if tp_gate:
                    popup_open = (len(action.locate(screen.copy(), self.imgs['jingong'], 0)) > 0 or
                                  len(action.locate(screen.copy(), self.imgs['jingong2'], 0)) > 0 or
                                  len(action.locate(screen.copy(), self.imgs['jingong3'], 0)) > 0)
                #券零判定：检测「结界挑战券不足」toast(暗像素启发式，不用数字显示——
                #10/30、20/30、30/30的第二位数字都是0，数字偏移校验会误判为0/30，实测1.000)。
                #仅在进攻弹窗未打开时检测：点券为0的进攻后弹窗关闭、toast压在突破列表上，
                #此时X可见+暗色横幅才是真信号；弹窗帧一律跳过
                if (not popup_open) and quanbuzu_now(screen):
                    self.message_output('出现「结界挑战券不足」：突破券已为0，关闭突破')
                    hj_done = True
                if not hj_done and tp_gate and (not popup_open) and 'po' in self.imgs:
                    slots, misses, fails = po_slots(screen)
                    n_broken = sum(slots)
                    self.message_output('破角标槽位：%d/9，失败标对手%d个' % (n_broken, len(fails)))
                    if n_broken >= 9:
                        #真全破：留在界面等刷新换一批，每2s复查；
                        #刷新按钮变无CD样式就主动点；超时才关闭回绘卷地图
                        self.message_output('结界全破且券未归零：等刷新换一批(最多120秒)')
                        deadline = time.time() + 120
                        refreshed = False
                        while self.isRunning and time.time() < deadline:
                            if self.sleep_fast(2.0): return
                            fr = action.screenshot(self.thread_id)
                            if fr is None or not hasattr(fr, 'shape'):
                                continue
                            sl2, _, _ = po_slots(fr)
                            if sum(sl2) < 9:
                                self.message_output('对手已刷新，重新截屏进攻')
                                refreshed = True
                                break
                            sp = action.locate(fr.copy(), self.imgs['shuaxin'], 0)
                            if len(sp) > 0:
                                sw = self.imgs['shuaxin'][0].shape[1]
                                sh = self.imgs['shuaxin'][0].shape[0]
                                xy = action.cheat(sp[0], sw, sh)
                                action.touch(xy, self.thread_id)
                        if refreshed:
                            continue    #刷新完成，重新截屏走正常进攻流程
                        self.message_output('等待刷新超时，关闭突破回绘卷地图')
                        hj_done = True
                    elif n_broken <= 8 and (len(misses) > 0 or len(fails) > 0):
                        #还有未破结界(0/9=全新一批全部未破,1~8/9=部分已破)：
                        #点未破卡进攻。结算层已由上方dianjijixu优先分支处理，
                        #此处0/9即全新列表，直接开打
                        #失败过(金色绶带标)的对手排到最后：优先打没失败过的，
                        #避免进来就重复打已经失败过的对手；只剩失败过的才继续打
                        if len(misses) > 0:
                            pool = misses
                        else:
                            #破角标+失败标=9：未破的全是失败过的对手——
                            #点「刷新」换一批新对手，不重复打打不过的(用户要求)。
                            #刷新带确认弹窗(「刷新后攻破记录进度将重置」)，需点确定
                            sp = action.locate(screen.copy(), self.imgs['shuaxin'], 0)
                            if len(sp) > 0:
                                self.message_output('破%d/9+失败标%d=9：点刷新换一批新对手'
                                                    % (n_broken, len(fails)))
                                sw = self.imgs['shuaxin'][0].shape[1]
                                sh = self.imgs['shuaxin'][0].shape[0]
                                xy = action.cheat(sp[0], sw, sh)
                                action.touch(xy, self.thread_id)
                                if self.sleep_fast(1.2): return
                                #点确认弹窗的「确定」；无弹窗(直接刷新)则跳过
                                fr = action.screenshot(self.thread_id)
                                qp = action.locate(fr.copy(), self.imgs['queding'], 0) \
                                    if fr is not None and hasattr(fr, 'shape') else []
                                if len(qp) > 0:
                                    qw = self.imgs['queding'][0].shape[1]
                                    qh = self.imgs['queding'][0].shape[0]
                                    xy = action.cheat(qp[0], qw, qh)
                                    action.touch(xy, self.thread_id)
                                    self.message_output('确认刷新(攻破记录进度重置)')
                                    if self.sleep_fast(1.5): return
                                continue    #刷新完成，重新截屏识别新一批
                            #刷新按钮是CD/禁用样式(如「刷新02:48」，与shuaxin模板不匹配)：
                            #破+失败=9又换不了对手，留在突破里没意义——直接关闭突破
                            #回绘卷地图转探索(用户要求)
                            self.message_output('破%d/9+失败标%d=9，刷新CD禁用：关闭突破回绘卷地图转探索'
                                                % (n_broken, len(fails)))
                            hj_done = True
                        if not hj_done:
                            #失败换下一个：排除刚进攻过的对手(last_attacked)，
                            #跳到下一个未破结界；若唯一剩下的就是刚败的那个，也继续打
                            target = None
                            for m in pool:
                                if last_attacked is None or \
                                        abs(m[0]-last_attacked[0]) > 60 or abs(m[1]-last_attacked[1]) > 60:
                                    target = m
                                    break
                            if target is None:
                                target = pool[0]
                                self.message_output('只剩刚败的对手未破，继续进攻')
                            else:
                                self.message_output('检测到未破结界，点击该对手进攻')
                            last_attacked = target
                            xy = action.cheat(target, 60, 30)
                            action.touch(xy, self.thread_id)
                            if self.sleep_fast(1.2): return
                            continue    #重新截屏：弹窗出现后由奖励循环点进攻
                if hj_done:
                    #进攻弹窗可能开着：点右侧「个人」字样关弹窗(直接点X只关弹窗关不掉突破)
                    gp = action.locate(screen.copy(), self.imgs['gerentupo'], 0)
                    if len(gp) > 0:
                        self.message_output('点「个人」字样关闭进攻弹窗')
                        xy = action.cheat(gp[0], 25, 40)
                        action.touch(xy, self.thread_id)
                        if self.sleep_fast(0.8): return
                    #点X最多3次(若弹窗未关掉第一次可能只关弹窗)，每次等X消失
                    for _try in range(3):
                        fr = action.screenshot(self.thread_id)
                        if fr is None or not hasattr(fr, 'shape'):
                            return
                        xp = action.locate(fr, self.imgs['hj_tupo_x'], 0)
                        if len(xp) == 0:
                            break   #突破界面已关闭
                        xy = action.cheat(xp[0], 60, 55)
                        action.touch(xy, self.thread_id)
                        if self.sleep_fast(0.8): return
                    self._wait_tpl_gone('hj_tupo_x', 8)
                    return

            #寮突破判断
            if liaotu==None:
                want = self.imgs['liaotupo']
                size = want[0].shape
                h, w , ___ = size
                pts = action.locate(screen,want,0)
                if not len(pts) == 0:
                    liaotu=True
                    self.message_output('寮突破')

                want = self.imgs['gerentupo']
                size = want[0].shape
                h, w , ___ = size
                pts = action.locate(screen,want,0)
                if not len(pts) == 0:
                    liaotu=False
                    self.message_output('个人突破')

            #避免寮突失败次数太多
            if liaotu:
                want = self.imgs['tuposhibai']
                size = want[0].shape
                h, w , ___ = size
                pts = action.locate(screen,want,0)
                if len(pts) >= 4:
                    self.message_output('寮突破失败次数：'+str(len(pts)))
                    self.message_output('向上滑')
                    action.swipe(pts[len(pts)-1],self.thread_id,0,-100)
                    self.sleep_fast(2)
                    continue

            #奖励
            #dianjijixu放最前：3/6/9宝箱/胜利结算都带「点击屏幕继续」，
            #jiangli等奖励图标在这些画面上得分1.0，必须先点继续否则死循环查奖励属性
            matched=False
            for i in ['dianjijixu','jujue','queding',\
                      'tuposhangxian','shibai','ying','jiangli','jixu',\
                      'jingong','jingong2','jingong3',\
                      'lingxunzhang','lingxunzhang2','lingxunzhang4',\
                      'shuaxin','zhunbei']:
                #跳过刷新按钮：否则每帧命中狂点刷新6次即退出，
                #永远轮不到点对手进攻；绘卷靠券不足弹窗退出，无需刷新对手
                if i == 'shuaxin':
                    continue
                want=self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target=screen
                pts=action.locate(target,want,0)
                if not len(pts)==0:
                    matched=True
                    fb=0   #命中目标即复位交替计数
                    #进攻CD：不干等60秒，直接回绘卷地图转探索
                    if i == 'tuposhangxian':
                        self.message_output('绘卷模式：突破进攻CD，返回绘卷地图转探索')
                        return
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    if refresh>6:
                        self.message_output('重复次数上限')
                        return

                    t = random.randint(50,100) / 100
                    if i == 'shibai' and refresh==0:
                        if cishu>0:
                            cishu = cishu - 1
                        self.message_output('进攻总次数：'+str(cishu))
                        t = random.randint(50,100) / 100
                    elif 'jingong' in i:
                        if refresh==0:
                            cishu=cishu+1
                        self.message_output('进攻总次数：'+str(cishu))
                        t = random.randint(500,800) / 100
                    elif 'lingxunzhang' in i:
                        t = random.randint(100,200) / 100
                    self.message_output(i)
                    #绘卷模式：突破靠券不足弹窗退出，不受cishu_max限制
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    #券零关键检测：点「进攻」后1.0秒内判断(弹窗帧toast暗像素无法与
                    #弹窗本身的压暗区分，参照区条件又会挡掉弹窗帧真信号，实测漏检)。
                    #改用双判据：
                    #A. 进攻弹窗仍开着=进攻未生效——券>0时点进攻弹窗立即关闭进战斗，
                    #   券=0时点进攻弹窗保持不动(toast弹在弹窗上方，实测狂点进攻)
                    #B. toast压在突破列表上(弹窗已关时quanbuzu_now可检)
                    if 'jingong' in i:
                        if self.sleep_fast(1.0): return
                        fr = action.screenshot(self.thread_id)
                        quans = False
                        if fr is not None and hasattr(fr, 'shape'):
                            if (len(action.locate(fr.copy(), self.imgs['jingong'], 0)) > 0 or
                                    len(action.locate(fr.copy(), self.imgs['jingong2'], 0)) > 0 or
                                    len(action.locate(fr.copy(), self.imgs['jingong3'], 0)) > 0):
                                quans = True
                            elif quanbuzu_now(fr):
                                quans = True
                        if quans:
                            self.message_output('进攻未生效(结界挑战券不足)：突破券已为0，关闭突破')
                            #进攻弹窗开着：先点「个人」字样关弹窗，再点X关突破
                            gp = action.locate(screen.copy(), self.imgs['gerentupo'], 0)
                            if len(gp) > 0:
                                self.message_output('点「个人」字样关闭进攻弹窗')
                                xy = action.cheat(gp[0], 25, 40)
                                action.touch(xy, self.thread_id)
                                if self.sleep_fast(0.8): return
                            for _try in range(3):
                                fr = action.screenshot(self.thread_id)
                                if fr is None or not hasattr(fr, 'shape'):
                                    return
                                xp = action.locate(fr, self.imgs['hj_tupo_x'], 0)
                                if len(xp) == 0:
                                    break   #突破界面已关闭
                                xy = action.cheat(xp[0], 60, 55)
                                action.touch(xy, self.thread_id)
                                if self.sleep_fast(0.8): return
                            self._wait_tpl_gone('hj_tupo_x', 8)
                            return
                        if self.sleep_fast(max(t-1.0, 0.3)): return
                        break
                    if self.sleep_fast(t): return
                    break

            #兜底：突破列表无任何可点目标(无勋章/无进攻弹窗)时交替处理：
            #先点第一张对手卡片(9宫格固定布局)弹进攻按钮；若下一帧仍无可点目标
            #(卡片弹出的是资料页/社交菜单，说明这批对手已破/不可攻)，则点「刷新」
            #按钮换一批——刷新没有进攻倒计时样式，随时可点。命中任何目标即复位计数。
            if not matched:
                #X不可见=不在突破列表(战斗进行中/结算遮挡)：此时点卡位坐标会
                #点在战斗画面上且无意义，还不该累计fb计数(实测战斗约70秒，
                #盲点10次提前退出导致整轮突破中断)——纯等待战斗结束
                if len(action.locate(screen.copy(), self.imgs['hj_tupo_x'], 0)) == 0:
                    if self.sleep_fast(2.0): return
                    continue
                if fb > 10:
                    self.message_output('突破列表兜底交替10次仍无目标，退出')
                    return
                if fb % 2 == 0:
                    sx = screen.shape[1] / 1136
                    sy = screen.shape[0] / 640
                    self.message_output('无可点目标，点第一个对手')
                    tgt = (int(260*sx), int(180*sy))
                    last_attacked = tgt
                    xy = action.cheat(tgt, 100, 60)
                    action.touch(xy, self.thread_id)
                    if self.sleep_fast(1.5): return
                else:
                    fresh = action.screenshot(self.thread_id)
                    sw = self.imgs['shuaxin'][0].shape[1]
                    sh = self.imgs['shuaxin'][0].shape[0]
                    sp = action.locate(fresh, self.imgs['shuaxin'], 0) if fresh is not None and hasattr(fresh, 'shape') else []
                    if len(sp) > 0:
                        self.message_output('对手不可攻，点刷新按钮换一批')
                        xy = action.cheat(sp[0], sw, sh)
                        action.touch(xy, self.thread_id)
                    else:
                        self.message_output('刷新按钮不在屏幕，跳过本次')
                fb = fb + 1
                if self.sleep_fast(2.0): return

    ########################################################
    #御魂司机
    def yuhun(self):
        last_click=''
        cishu=0
        refresh=0
        
        while self.isRunning:
            #截屏
            screen=action.screenshot(self.thread_id)
            
            #self.message_output('screen shot ok',time.ctime())
            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足')
                return

            #自动点击通关结束后的页面
            for i in ['jujue','tiaozhan','tiaozhan2',\
                      'moren','queding','zhidao','querenyuhun','ying',\
                      'jiangli','jiangli2',\
                      'jixu','shibai']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    elif i=='querenyuhun':
                        refresh=refresh+2
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    if i == 'tiaozhan' or i=='tiaozhan2':
                        if refresh==0:
                            cishu=cishu+1
                        self.message_output('挑战次数：'+str(cishu)+'/'+str(self.cishu_max))
                        t=random.randint(100,200)/100
                    else:
                        self.message_output(i)
                        t = random.randint(50,100) / 100
                    if refresh>6 or cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
                        return
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    if self.sleep_fast(t): return
                    break
        
    ########################################################
    #御魂打手
    def yuhun2(self):
        last_click=''
        cishu=0
        refresh=0
        while self.isRunning:
            #截屏
            screen=action.screenshot(self.thread_id)
            
            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足')
                return

            #自动点击通关结束后的页面
            for i in ['jujue','moren','queding','querenyuhun','zhidao',\
                      'ying','jiangli','jiangli2','jixu',\
                      'jieshou2','jieshou','shibai']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    elif i=='querenyuhun':
                        refresh=refresh+2
                    else:
                        refresh=0
                    
                    #self.message_output('重复次数：',refresh)
                    if refresh>6:
                        self.message_output('进攻次数上限')
                        return
                    elif refresh==0 and 'jiangli' in i and not last_click=='querenyuhun':
                        #self.message_output('last',last_click)
                        cishu=cishu+1
                        self.message_output('挑战次数：'+str(cishu)+'/'+str(self.cishu_max))
                    if 'jieshou' in i:
                        a,b=pts[0]
                        if a<100:
                            break
                        t = random.randint(150,300) / 100
                    else:
                        t = random.randint(0,15) / 100
                    self.message_output(i)
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    last_click=i
                    if self.sleep_fast(t): return
                    break
                

    ########################################################
    #御魂单人
    def yuhundanren(self):
        last_click=''
        cishu=0
        refresh=0
        
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)
            
            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足')
                return

            for i in ['jujue','querenyuhun','zhidao','ying','jiangli','jiangli2','jixu','zhunbei','guanbi',\
                      'tiaozhan','tiaozhan2','tiaozhan3','tiaozhan4','queding','tancha','shibai']:
                want=self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target=screen
                pts=action.locate(target,want,0)
                if not len(pts)==0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    self.message_output(i)
                    if 'tiaozhan' in i:
                        if refresh==0:
                            cishu=cishu+1
                        self.message_output('挑战次数：'+str(cishu)+'/'+str(self.cishu_max))
                        t = random.randint(300,500) / 100
                    else:
                        t = random.randint(15,30) / 100
                    if refresh>6 or cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
                        return
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    if self.sleep_fast(t): return
                    break

    ########################################################
    #探索司机
    def gouliang(self):
        last_click=''
        cishu=0
        refresh=0
        right = (654, 420)
        left = (454, 420)
        
        boss_done=False
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)

            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足 ')
                return

            want = self.imgs['queren']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('确认退出')
                try:
                    queding = pts[1]
                except:
                    queding = pts[0]
                xy = action.cheat(queding, w, h)
                action.touch(xy,self.thread_id)
                t = random.randint(15,30) / 100
                if self.sleep_fast(t): return

            #设定目标，开始查找
            #进入后
            want=self.imgs['guding']

            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                #self.message_output('正在地图中')
                want = self.imgs['xiao']
                pts = action.locate(screen,want,0)
                
                if not len(pts) == 0:
                    pass
                    #self.message_output('组队状态中')
                else:
                    self.message_output('退出重新组队')
                    boss_done=True
                    for i in ['queren', 'queren2','tuichu','tuichu2']:
                        want = self.imgs[i]
                        size = want[0].shape
                        h, w , ___ = size
                        pts = action.locate(screen,want,0)
                        
                        if not len(pts) == 0:
                            if last_click==i:
                                refresh=refresh+1
                            else:
                                refresh=0
                            last_click=i
                            #self.message_output('重复次数：',refresh)
                            if refresh>6:
                                self.message_output('进攻次数上限')
                                return
                            
                            self.message_output('退出中'+i)
                            try:
                                queding = pts[1]
                            except:
                                queding = pts[0]
                            xy = action.cheat(queding, w, h)
                            action.touch(xy,self.thread_id)
                            t = random.randint(50,80) / 100
                            if self.sleep_fast(t): return
                            break

                for i in ['weishi','boss', 'jian','jian2','boss2']:
                    want = self.imgs[i]
                    size = want[0].shape
                    h, w , ___ = size
                    target = screen
                    pts = action.locate(target,want,0)
                    if not len(pts) == 0:
                        if 'boss' in i:
                            boss_done=True
                            i='jian'
                        if last_click==i:
                            refresh=refresh+1
                        else:
                            refresh=0
                        last_click=i
                        #self.message_output('重复次数：',refresh)
                        if refresh>6:
                            self.message_output('重复次数上限：'+i)
                            return
                        if i=='weishi':
                            left = (100, 420)
                            pts[0]=left
                            self.message_output('关闭喂食')
                        xy = action.cheat(pts[0], w, h)
                        action.touch(xy,self.thread_id)
                        time.sleep(0.5)
                        break

                if len(pts)==0:
                    if not boss_done:
                        self.message_output('向右走')
                        xy = action.cheat(right, 10, 10)
                        action.touch(xy,self.thread_id)
                        t = random.randint(100,300) / 100
                        if self.sleep_fast(t): return

            for i in ['jujue','queding','ying','querenyuhun',\
                      'jiangli','jixu',\
                      'tiaozhan','ditu','weishi']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    if i=='tiaozhan' and refresh==0:
                        boss_done=False
                        cishu=cishu+1
                        self.message_output('挑战次数：'+str(cishu)+'/'+str(self.cishu_max))
                    #self.message_output('重复次数：',refresh)
                    if refresh>6 or cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
                        return
                    self.message_output(i)
                    xy = action.cheat(pts[0], w, h )
                    action.touch(xy,self.thread_id)
                    if i=='queding':
                        t = random.randint(150,200) / 100
                    elif 'tiaozhan' in i:
                        t = random.randint(150,300) / 100
                    else:
                        t = random.randint(15,30) / 100
                    if self.sleep_fast(t): return
                    break

    ########################################################
    #探索打手
    def gouliang2(self):
        last_click=''
        refresh=0
        cishu=0
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)
            
            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足 ')
                return
            
            #进入后
            want = self.imgs['guding']
            pts = action.locate(screen,want,0)
            if not len(pts) == 0:
                #self.message_output('正在地图中')
                want = self.imgs['xiao']
                pts = action.locate(screen,want,0)
                
                if not len(pts) == 0:
                    pass
                    #self.message_output('组队状态中')
                else:
                    self.message_output('退出重新组队')
                    
                    for i in ['queren', 'queren2','tuichu','tuichu2']:
                        want = self.imgs[i]
                        size = want[0].shape
                        h, w , ___ = size
                        pts = action.locate(screen,want,0)
                        
                        if not len(pts) == 0:
                            if last_click==i:
                                refresh=refresh+1
                            else:
                                refresh=0
                            last_click=i
                            #self.message_output('重复次数：',refresh)
                            if refresh>6:
                                self.message_output('进攻次数上限')
                                return
                            
                            self.message_output('退出中'+i)
                            try:
                                queding = pts[1]
                            except:
                                queding = pts[0]
                            xy = action.cheat(queding, w, h)
                            action.touch(xy,self.thread_id)
                            t = random.randint(50,80) / 100
                            if self.sleep_fast(t): return
                            break
                    continue

            for i in ['jujue','jieshou','querenyuhun','ying',\
                      'jiangli','jixu']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    if i=='jieshou':
                        a,b=pts[0]
                        if a<100:
                            break
                        if refresh==0:
                            cishu=cishu+1
                            self.message_output('挑战次数：'+str(cishu)+'/'+str(self.cishu_max))
                    #self.message_output('重复次数：',refresh)
                    if refresh>6 or cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
                        return
                    self.message_output(i)
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    if i=='jieshou' or i=='jieshou1':
                        t = random.randint(150,300) / 100
                    else:
                        t = random.randint(15,30) / 100
                    if self.sleep_fast(t): return
                    break
                
    ########################################################
    #探索单人
    def gouliang3(self, count_limit=None):
        #count_limit: 显式次数上限。默认 None 时沿用 self.cishu_max(功能7原行为不变)；
        #绘卷(15)调用时显式传 25，避免用全局标志侵入本函数。
        limit = count_limit if count_limit is not None else self.cishu_max
        last_click=''
        cishu=0
        refresh=0
        right = (664, 520)
        left = (454, 420)
        
        boss_done=False
        boss_done_time=None
        baoxiang_seen=False
        baoxiang_wait=None
        baoxiang_first=None
        right_count=0
        walk_dir='right'
        last_chest_log=0.0
        stuck_count=0
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)
            
            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足')
                return

            want = self.imgs['queren']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            #x1,x2 = upleft, (965, 522)
            #target = action.cut(screen, x1, x2)
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('确认退出')
                try:
                    queding = pts[1]
                except:
                    queding = pts[0]
                xy = action.cheat(queding, w, h)
                action.touch(xy,self.thread_id)
                t = random.randint(15,30) / 100
                if self.sleep_fast(t): return

            
            #设定目标，开始查找
            #进入后（固定阵容图标有亮/暗两种开关状态，任一命中即视为在地图中）
            pts = action.locate(screen,self.imgs['guding'],0)
            if len(pts) == 0:
                pts = action.locate(screen,self.imgs['guding2'],0)
            if not len(pts) == 0:
                self.message_output('正在地图中')
                #限时宝箱奖励（左下角图标带倒计时，限时消失，最高优先点击领取）
                #图标有脉冲动画且槽位不固定，滑动窗口扫描红色填充率：
                #宝箱图标中心为红色实心(>=0.4)，妖气图标红环窗口最高约0.29
                #注意：action.screenshot返回RGB顺序，红色是第0通道
                rr = screen[:,:,0].astype(np.int16)
                gg = screen[:,:,1].astype(np.int16)
                bb = screen[:,:,2].astype(np.int16)
                redm = (rr>140)&(rr-gg>50)&(rr-bb>50)
                chest_pos = None
                best = 0.0
                bestx = 0
                for cx in range(30, 460, 10):
                    v = redm[471:504, cx-15:cx+16].mean()
                    if v > best:
                        best = v
                        bestx = cx
                if best >= 0.4:
                    chest_pos = (bestx + 10, 487)
                if chest_pos is None and best >= 0.12 and best > last_chest_log + 0.05:
                    #诊断：接近阈值但未达标时输出，便于定位漏检原因
                    self.message_output('宝箱检测:最大红色填充%.2f(阈值0.40)' % best)
                    last_chest_log = best
                if not chest_pos is None:
                    self.message_output('发现限时宝箱奖励，点击领取')
                    xy = action.cheat(chest_pos, 30, 20)
                    action.touch(xy,self.thread_id)
                    #奖励弹层不会自动关闭，需点击「点击屏幕继续」(底部居中)退出，
                    #用jiangli奖励横幅判断弹层是否还在
                    for _ in range(10):
                        t = random.randint(80,120) / 100
                        if self.sleep_fast(t): return
                        sc2 = action.screenshot(self.thread_id)
                        if not isinstance(sc2, np.ndarray):
                            break
                        p2 = action.locate(sc2, self.imgs['jiangli'], 0)
                        if len(p2) == 0:
                            break
                        self.message_output('点击屏幕继续关闭宝箱奖励弹层')
                        xy2 = action.cheat((590,612), 60, 10)
                        action.touch(xy2,self.thread_id)
                    continue
                for i in ['boss','boss2','jian','jian2']:
                    want = self.imgs[i]
                    size = want[0].shape
                    h, w , ___ = size
                    target = screen
                    pts = action.locate(target,want,0)
                    if not len(pts) == 0:
                        if 'boss' in i:
                            boss_done=True
                            boss_done_time=time.time()
                        if last_click==i:
                            refresh=refresh+1
                        else:
                            refresh=0
                        last_click=i
                        #self.message_output('重复次数：',refresh)
                        if refresh>6:
                            self.message_output('进攻次数上限')
                            return
                        
                        self.message_output('点击小怪'+i)
                        xy = action.cheat(pts[0], w, h)
                        action.touch(xy,self.thread_id)
                        time.sleep(0.5)
                        #发现小怪：重置走图方向计数
                        right_count=0
                        walk_dir='right'
                        break

                if len(pts)==0:
                    refresh=0
                    if not boss_done:
                        #向右连走10次没发现小怪则改向左走，向左10次没发现再切回向右
                        if walk_dir=='right':
                            right_count=right_count+1
                            if right_count>10:
                                walk_dir='left'
                                right_count=0
                                self.message_output('向右10次未发现小怪，改为向左走')
                        else:
                            right_count=right_count+1
                            if right_count>10:
                                walk_dir='right'
                                right_count=0
                                self.message_output('向左10次未发现小怪，改为向右走')
                        if walk_dir=='right':
                            self.message_output('向右走')
                            xy = action.cheat(right, 20, 10)
                        else:
                            self.message_output('向左走')
                            xy = action.cheat(left, 20, 10)
                        action.touch(xy,self.thread_id)
                        t = random.randint(100,300) / 100
                        if self.sleep_fast(t): return
                        continue
                    else:
                        #打完boss后拾取全部宝箱(0-n个)，最后一箱消失后连续5秒无宝箱才退出
                        want = self.imgs['baoxiang']
                        size = want[0].shape
                        h, w , ___ = size
                        pts = action.locate(screen,want,0)
                        now = time.time()
                        exit_now = False
                        if not len(pts) == 0:
                            #有宝箱：标记已见过，持续拾取
                            baoxiang_seen = True
                            baoxiang_wait = None
                            if baoxiang_first is None:
                                baoxiang_first = now
                            if now - baoxiang_first > 60:
                                #长时间点不掉，防死循环
                                self.message_output('宝箱拾取超时(60s)，准备退出')
                                exit_now = True
                            else:
                                self.message_output('发现宝箱，点击拾取')
                                xy = action.cheat(pts[0], w, h)
                                action.touch(xy,self.thread_id)
                                t = random.randint(30,60) / 100
                                if self.sleep_fast(t): return
                                # 主动关闭"获得奖励"弹层（多宝箱时不会自动关闭）
                                # 实测：必须点击"获得奖励"标题右缘+20px(695,209)才能关闭，
                                # 点标题本身或弹层内部都无效
                                self.message_output('尝试关闭奖励弹层')
                                close_deadline = time.time() + 10
                                while time.time() < close_deadline:
                                    sc2 = action.screenshot(self.thread_id)
                                    if not isinstance(sc2, np.ndarray):
                                        break
                                    # 用弹层面板的米黄底色判断弹层是否还在
                                    roi2 = sc2[245:400, 330:800].astype(np.int16)
                                    mx2 = roi2.max(axis=2)
                                    mn2 = roi2.min(axis=2)
                                    if ((mx2 > 165) & ((mx2 - mn2) < 60)).mean() < 0.5:
                                        break   # 弹层已消失
                                    self.message_output('点击标题右侧关闭弹层')
                                    action.touch((695, 209), self.thread_id)
                                    if self.sleep_fast(0.8): return
                        else:
                            #无宝箱
                            if not baoxiang_seen:
                                #还没见过任何宝箱 → boss刚死，宝箱可能还没刷
                                if boss_done_time is not None and now - boss_done_time > 30:
                                    self.message_output('boss死后30秒未发现宝箱，准备退出')
                                    exit_now = True
                                else:
                                    #继续等，不启动5秒倒计时
                                    time.sleep(0.3)
                                    continue
                            else:
                                #至少见过一次宝箱，现在找不到 → 最后一个可能已消失
                                baoxiang_first = None
                                if baoxiang_wait is None:
                                    baoxiang_wait = now
                                if now - baoxiang_wait >= 5:
                                    self.message_output('最后一箱消失5秒，准备退出')
                                    exit_now = True
                        if exit_now:
                            self.message_output('准备退出')
                            for i in ['tuichu','tuichu2']:
                                want = self.imgs[i]
                                size = want[0].shape
                                h, w , ___ = size
                                pts = action.locate(screen,want,0)
                                if not len(pts) == 0:
                                    self.message_output('退出中'+i)
                                    try:
                                        queding = pts[1]
                                    except:
                                        queding = pts[0]
                                    xy = action.cheat(queding, w, h)
                                    action.touch(xy,self.thread_id)
                                    t = random.randint(50,80) / 100
                                    if self.sleep_fast(t): return
                        elif len(pts) == 0:
                            time.sleep(0.3)
                    continue

            clicked=False
            for i in ['jujue','querenyuhun',\
                      'tansuo','ying','jiangli','jixu','c28','ditu']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    if refresh==0 and i=='tansuo':
                        cishu=cishu+1
                        self.message_output('探索次数：'+str(cishu)+'/'+str(limit))
                        boss_done=False
                        boss_done_time=None
                        baoxiang_seen=False
                        baoxiang_wait=None
                        baoxiang_first=None
                        right_count=0
                        walk_dir='right'
                    #次数上限：功能7默认保持原判据(cishu>limit)行为不变；
                    #绘卷(显式传count_limit)用 cishu>=limit，跑满即return回huijuan主控
                    reached = (cishu >= limit) if (count_limit is not None) else (cishu > limit)
                    if refresh>6 or reached:
                        self.message_output('探索次数上限(%d/%d)' % (cishu, limit))
                        return
                    self.message_output(i)
                    xy = action.cheat(pts[0], w, h )
                    action.touch(xy,self.thread_id)
                    clicked=True
                    stuck_count=0
                    t = random.randint(15,30) / 100
                    if self.sleep_fast(t): return
                    break

            if not clicked:
                #异常界面兜底：不在地图上且所有模板都未命中时（如误入结界突破），
                #需连续多次未命中才判定卡死，避免进图加载瞬间箭头先渲染而误点退出
                stuck_count = stuck_count + 1
                t = random.randint(25,35) / 100
                if self.sleep_fast(t): return
                if stuck_count >= 4:
                    stuck_count = 0
                    for i in ['tuichu','tuichu2']:
                        want = self.imgs[i]
                        size = want[0].shape
                        h, w , ___ = size
                        pts = action.locate(screen,want,0)
                        if not len(pts) == 0:
                            self.message_output('异常界面，点击'+i+'返回')
                            xy = action.cheat(pts[0], w, h)
                            action.touch(xy,self.thread_id)
                            t = random.randint(50,80) / 100
                            if self.sleep_fast(t): return
                            break

    ########################################################
    #百鬼
    def baigui(self):
        last_click=''
        refresh=0
        cishu=0
        
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)

            #设定目标，开始查找
            #进入后
            for i in ['baigui','douzi','gailv','douzihuoqu','miaozhun','baiguijieshu',\
                    'jinru']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                        last_click=i
                    if i=='jinru':
                        if refresh==0:
                            cishu=cishu+1
                        self.message_output('进入百鬼:'+str(cishu)+'/'+str(self.cishu_max))
                        if refresh>5 or cishu>self.cishu_max:
                            self.message_output('进攻次数上限')
                            return
                    elif i=='douzi':
                        self.message_output('增加豆子数量')
                        xy = action.cheat(pts[0], w, h )
                        action.swipe(xy,self.thread_id,200,0)
                        continue
                    self.message_output('点击'+i)
                    xy = action.cheat(pts[0], w, h )
                    action.touch(xy,self.thread_id)
                    t = random.randint(15,30) / 100
                    if self.sleep_fast(t): return
                    break

            i='inbaigui'
            want=self.imgs[i]
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                #self.message_output('正在百鬼中')
                i='blank'
                want = self.imgs[i]
                target = screen
                pts = action.locate(target,want,0)
                if len(pts) == 0:
                    refresh=0
                    #小怪出现！
                    self.message_output('点击小怪')
                    pts2 = (640, 450)
                    xy = action.cheat(pts2, 100, 80)
                    action.touch(xy,self.thread_id)
                    t = random.randint(15,30) / 100
                    if self.sleep_fast(t): return
                    continue

            i='kaishi'
            want = self.imgs[i]
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                refresh=0
                last_click=i
                self.message_output('选择押注界面')
                i='ya'
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts2 = action.locate(target,want,0)
                if not len(pts2) == 0:
                    self.message_output('点击开始')
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    t = random.randint(15,30) / 100
                    if self.sleep_fast(t): return
                else:
                    #选择押注
                    index=random.randint(0,2)
                    xmid=1136/2
                    pts2 = (xmid+(index-1)*330, 420)
                    self.message_output('选择押注: '+str(index))
                    xy = action.cheat(pts2, w, h-10 )
                    action.touch(xy,self.thread_id)
                    t = random.randint(100,300) / 100
                    if self.sleep_fast(t): return

                    self.message_output('点击开始')
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    t = random.randint(100,200) / 100
                    if self.sleep_fast(t): return


    ########################################################
    #斗技
    def douji(self):
        last_click=''
        doujipaidui=0
        refresh=0
        cishu=0
        
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)

            for i in ['jujue','shoudong','zidong','queren',\
                      'douji','douji2','douji3','douji4','douji5',\
                      'doujilianxi','doujizidong',\
                      'doujiqueren','doujiend','ying','jixu',\
                      'zhunbei','zhunbei2',\
                      'doujiquxiao','guanbi']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    #self.message_output(i)
                    if i in ['douji','douji2','douji3','douji4']:
                        i='douji'
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    if refresh==0 and i=='douji':
                        cishu=cishu+1
                        self.message_output('斗技次数：'+str(cishu)+'/'+str(self.cishu_max))
                        t = random.randint(150,300) / 100
                    elif i=='doujiquxiao':
                        refresh=0
                        doujipaidui=doujipaidui+1
                        self.message_output('斗技搜索:'+str(doujipaidui))
                        if doujipaidui>5:
                            doujipaidui=0
                            self.message_output('取消搜索')
                            cishu=cishu-1
                            t = random.randint(15,30) / 100
                        else:
                            break
                    else:
                        self.message_output(i)
                        t = random.randint(50,100) / 100
                    if refresh>60 or cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
                        return
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    if self.sleep_fast(t): return
                    break

    ########################################################
    #当前活动
    def huodong(self):
        last_click=''
        cishu=0
        
        refresh=0
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)

            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足 ')
                return
            
            #快路径：结算画面「点击屏幕继续」一出现立即点击，随后马上重新截屏，
            #跳过其余全部检测，保证第一时间退出奖励
            want = self.imgs['hddianji']
            size = want[0].shape
            h, w , ___ = size
            pts = action.locate(screen,want,0)
            if not len(pts) == 0:
                self.message_output('点击屏幕继续')
                xy = action.cheat(pts[0], w, h)
                action.touch(xy,self.thread_id)
                t = random.randint(20,40) / 100
                if self.sleep_fast(t): return
                continue

            # hddianji(点击屏幕继续)放最前：结算过渡动画期间优先点继续，
            # 避免其他模板先命中点到奖励上造成停顿
            for i in ['hddianji','jujue','querenyuhun','queding','hdend',\
                      'hdtiaozhan6','hdtiaozhan','hdtiaozhan2','hdfaxian','hdsousuo','hdsousuo2','zhunbei',\
                      'shibai','jixu','liaotianguanbi','hdshengli']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if 'hdtiaozhan' in i:
                        i='hdtiaozhan'
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    self.message_output(i)

                    t = 1
                    if 'hdtiaozhan' in i:
                        if refresh==0:
                            cishu=cishu+1
                            self.message_output('挑战次数：'+str(cishu)+'/'+str(self.cishu_max))
                        t=5
                    if cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
                        return
                    if refresh>6:
                        #连续点击无响应不再退出任务，等30秒后重试，保证长时间挂机不中断
                        self.message_output('重复点击无响应('+i+')，30秒后重试')
                        refresh=0
                        last_click=''
                        if self.sleep_fast(30): return
                        break
                    if 'hdsousuo' in i:
                        t=5
                    if i=='hdend':
                        if refresh==0:
                            self.message_output('疲劳度满，休息10分钟')
                            t = 10*60
                            if self.sleep_fast(t): return
                            break
                    elif i=='hddianji':
                        t=0
                        refresh=0
                    xy = action.cheat(pts[0], w, h)
                    action.touch(xy,self.thread_id)
                    #self.message_output('等待时间：',t)
                    if self.sleep_fast(t): return

    ##########################################################
    #合成结界卡
    def card(self):
        last_click=''
        refresh=0
        while self.isRunning:
            #截屏
            screen=action.screenshot(self.thread_id)
            
            for i in ['taiyin2','sanshinei','taiyin3']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    if refresh>6:
                        self.message_output('进攻次数上限')
                        return
                    
                    self.message_output('结界卡*'+i)
                    xy = action.cheat(pts[0], w/2, h-10)
                    action.touch(xy,self.thread_id)
                    break
            if len(pts) == 0:
                    self.message_output('结界卡不足')
                    return
            

            for i in range(2):
                #截屏
                im = np.array(mss.mss().grab(monitor))
                screen = cv2.cvtColor(im, cv2.COLOR_BGRA2BGR)

                want = self.imgs['taiyin']
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if len(pts) == 0:
                    self.message_output('结界卡不足')
                    return
                else:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click='taiyin'
                    #self.message_output('重复次数：',refresh)
                    if refresh>6:
                        self.message_output('进攻次数上限')
                        return
                    
                    self.message_output('结界卡'+i)
                    xy = action.cheat(pts[0], w/2, h-10 )
                    action.touch(xy,self.thread_id)

            #截屏
            screen=action.screenshot(self.thread_id)

            want = self.imgs['hecheng']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                if last_click==i:
                    refresh=refresh+1
                else:
                    refresh=0
                last_click='hecheng'
                #self.message_output('重复次数：',refresh)
                if refresh>6:
                    self.message_output('进攻次数上限')
                    return
                
                self.message_output('合成中。。。')
                xy = action.cheat(pts[0], w, h-10 )
                action.touch(xy,self.thread_id)

            time.sleep(1)

    ##########################################################
    #抽卡
    def chouka(self):
        last_click=None
        cishu=0
        
        while self.isRunning:
            #截屏
            screen=action.screenshot(self.thread_id)
            
            want = self.imgs['zaicizhaohuan']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                if cishu>self.cishu_max:
                    self.message_output('次数上限')
                    return
                cishu=cishu+1
                self.message_output('抽卡中：'+str(cishu)+'/'+str(self.cishu_max))
                xy = action.cheat(pts[0], w, h-10 )
                action.touch(xy,self.thread_id)
                t = random.randint(10,30) / 100
                if self.sleep_fast(t): return

    ##########################################################
    #蓝蛋升级
    def shengxing(self):
        last_click=''
        cishu=0
        refresh=0
        while self.isRunning:
            #截屏
            screen=action.screenshot(self.thread_id)
                
            for i in ['jineng','jixushengxing',\
                      'jixuyucheng','querenshengxing']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    if refresh>6:
                        self.message_output('进攻次数上限')
                        return
                    
                    self.message_output('升级中。。。'+i)
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    if i=='querenshengxing':
                        if refresh==0:
                            cishu=cishu+1
                        self.message_output('升级个数：'+str(cishu)+'/'+str(self.cishu_max))
                        t = random.randint(250,350) / 100
                    else:
                        t = random.randint(20,100) / 100
                        
                    if self.sleep_fast(t): return
                    
    ##########################################################
    #秘境召唤
    def mijing(self):
        last_click=''
        refresh=0
        while self.isRunning:
            #截屏
            screen=action.screenshot(self.thread_id)
            
            #检测聊天界面
            want = self.imgs['liaotianguanbi']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                #self.message_output('搜索秘境车中。。。')

                for i in ['jujue','mijingzhaohuan','mijingzhaohuan2']:
                    want = self.imgs[i]
                    size = want[0].shape
                    h, w , ___ = size
                    target = screen
                    pts = action.locate(target,want,0)
                    if not len(pts) == 0:
                        if last_click==i:
                            refresh=refresh+1
                        else:
                            refresh=0
                        last_click=i
                        #self.message_output('重复次数：',refresh)
                        if refresh>6:
                            self.message_output('进攻次数上限')
                            return
                        
                        self.message_output(i)
                        xy = action.cheat(pts[0], w, h-10 )
                        action.touch(xy,self.thread_id)
                        #t = random.randint(10,100) / 100
                        #if self.sleep_fast(t): return
                        break
            else:
                for i in ['jujue','canjia','liaotian']:
                    want = self.imgs[i]
                    size = want[0].shape
                    h, w , ___ = size
                    target = screen
                    pts = action.locate(target,want,0)
                    if not len(pts) == 0:
                        if last_click==i:
                            refresh=refresh+1
                        else:
                            refresh=0
                        last_click=i
                        #self.message_output('重复次数：',refresh)
                        if refresh>6:
                            self.message_output('进攻次数上限')
                            return
                        
                        if i=='canjia':
                            self.message_output('加入秘境召唤！'+i)
                        xy = action.cheat(pts[0], w, h-10 )
                        action.touch(xy,self.thread_id)
                        t = random.randint(10,30) / 100
                        if self.sleep_fast(t): return
                        break

    ########################################################
    #妖气封印和秘闻
    def yaoqi(self):
        global isRunning,cishu_max
        last_click=''
        cishu=0
        refresh=0
        while self.isRunning:   #直到取消，或者出错
            #截屏
            screen=action.screenshot(self.thread_id)
            
            #委派任务
            for i in ['jujue','jiangli','jixu','zhunbei',\
                      'shibai','zidongpipei','zudui2',\
                      'ying','tiaozhan3','tiaozhan4']:
                want = self.imgs[i]
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    if last_click==i:
                        refresh=refresh+1
                    else:
                        refresh=0
                    last_click=i
                    #self.message_output('重复次数：',refresh)
                    if i=='zidongpipei' or i=='tiaozhan3' or i=='tiaozhan4':
                        if refresh==0:
                            cishu=cishu+1
                        self.message_output('挑战次数：'+str(cishu)+'/'+str(self.cishu_max))
                        t=100/100
                    elif i=='shibai':
                        self.message_output('自动结束')
                        return
                    else:
                        self.message_output(i)
                        t = random.randint(30,80) / 100
                    if refresh>6 or cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
                        return
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    if self.sleep_fast(t): return
                    break
            
            #体力不足
            want = self.imgs['notili']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('体力不足')
                return

    ########################################################
    #契灵boss（单刷）
    #流程：主界面点「挑战」→(自动战斗,脚本不干预)→
    #      胜利后出现9999999伤害界面(点一下加速)→点击屏幕继续→回主界面
    #      失败后出现「结契失败」→点「放弃结契」→点击屏幕继续→回主界面
    #      不断重复直到次数上限
    def qilingdanren(self):
        cishu = 0               #已完成挑战次数
        last_state = ''         #上一次处理的界面状态，避免重复计数
        speed_clicked = False   #本轮是否已点过加速界面

        def wait_gone(name, max_sec=8):
            """事件驱动等待：点击后等目标界面真正消失才返回，不靠固定时长猜测。
               返回 True 表示中断或等待超时（异常），应停止脚本。"""
            deadline = time.time() + max_sec
            while self.isRunning and time.time() < deadline:
                if len(self.ql_locate(action.screenshot(self.thread_id), name)) == 0:
                    return False    #界面已消失，正常
                if self.sleep_fast(0.15):
                    return True
            self.message_output('等待[%s]界面消失超时，停止以免误操作' % name)
            return True

        def tap(name, pts):
            """点击：按模板尺寸做随机偏移，返回是否被中断"""
            w = self.imgs[name][0].shape[1]
            h = self.imgs[name][0].shape[0]
            xy = action.cheat(pts[0], w, h)
            action.touch(xy, self.thread_id)
            return self.sleep_fast(0.25)

        while self.isRunning:
            screen = action.screenshot(self.thread_id)

            #体力不足
            if len(self.ql_locate(screen, 'notili')) > 0:
                self.message_output('体力不足，停止')
                return

            #---- 战斗失败页（提升式神/御魂那个）：按约定停止 ----
            if len(self.ql_locate(screen, 'qiling_battlefail')) > 0:
                self.message_output('战斗失败（普通失败页），脚本停止')
                return

            #---- 契灵之境地图页（Boss打完退出/探查入口）：第14点不点探查，直接停止 ----
            # 注意：探查是第4点「御魂/御灵/契灵探查」的功能，本脚本不执行
            if len(self.ql_locate(screen, 'qiling_zhijing')) > 0:
                self.message_output('Boss已结束回到契灵之境，停止（探查属于第4点，本脚本不执行）')
                return

            #---- 状态1：主界面「挑战」按钮 ----
            pts = self.ql_locate(screen, 'qiling_tiaozhan')
            if len(pts) > 0:
                speed_clicked = False    #回到主界面，允许下一轮重新加速
                if last_state != 'tiaozhan':
                    cishu = cishu + 1
                    last_state = 'tiaozhan'
                if cishu > self.cishu_max:
                    self.message_output('挑战次数上限：%d/%d' % (cishu - 1, self.cishu_max))
                    return
                self.message_output('第%d次挑战，点击挑战' % cishu)
                if tap('qiling_tiaozhan', pts):
                    return
                #等主界面消失（已进入战斗/过场），避免连点挑战
                if wait_gone('qiling_tiaozhan', 10):
                    return
                continue

            #---- 状态2：胜利后 9999999 伤害界面（点击加速跳过）----
            pts = self.ql_locate(screen, 'qiling_speed')
            if len(pts) > 0:
                #伤害跳字界面可能持续数秒，但加速只需点一次，用标志位去重
                if not speed_clicked:
                    self.message_output('检测到伤害结算界面，点击加速')
                    if tap('qiling_speed', pts):
                        return
                    speed_clicked = True
                    last_state = 'speed'
                if self.sleep_fast(0.3):
                    return
                continue

            #---- 状态3：结契失败界面 → 点「放弃结契」----
            pts = self.ql_locate(screen, 'qiling_shibai')
            if len(pts) > 0:
                self.message_output('结契失败，放弃结契')
                fp = self.ql_locate(screen, 'qiling_fangqi')
                if len(fp) > 0:
                    if tap('qiling_fangqi', fp):
                        return
                else:
                    #兜底：按基准坐标点击放弃结契按钮中心
                    sx = screen.shape[1] / self.QL_BASE_W
                    sy = screen.shape[0] / self.QL_BASE_H
                    action.touch((int(441 * sx), int(568 * sy)), self.thread_id)
                    if self.sleep_fast(0.25):
                        return
                #事件驱动：等失败界面真正消失，期间不重复点击
                if wait_gone('qiling_shibai', 8):
                    return
                last_state = 'shibai'
                continue

            #---- 状态4：点击屏幕继续（奖励/结算界面）----
            pts = self.ql_locate(screen, 'qiling_jixu')
            if len(pts) > 0:
                self.message_output('点击屏幕继续')
                if tap('qiling_jixu', pts):
                    return
                #事件驱动：等「点击屏幕继续」界面真正消失（淡出动画可能2秒+），
                #期间绝不重复点击，避免动画期二次命中点偏误触退回地图
                if wait_gone('qiling_jixu', 8):
                    return
                last_state = 'jixu'
                continue

            #---- 未匹配到任何已知界面：可能是战斗动画/加载中，等待 ----
            if self.sleep_fast(0.2):
                return

    ########################################################
    #绘卷(15, k28)：绘卷主地图为枢纽，探索单刷25次 ↔ 结界突破 循环
    #流程：绘卷地图→妖气探索→章节界面→探索25次→回地图→结界突破→券尽回地图→循环
    def huijuan(self):
        #绘卷(15,k28)独立功能：绘卷主地图为枢纽，探索单刷 ↔ 结界突破 交替循环。
        #不依赖14点，也不通过全局标志改写其它功能；只用显式参数复用子流程。
        #次数含义：GUI「次数」框=每轮探索次数；「循环」框=探索N次+突破1次的循环轮数(inf=不限)。
        #突破次数不在此控制，靠突破券归零/CD自然结束当轮。
        TANSUO_COUNT = self.cishu_max if (self.cishu_max and self.cishu_max != float('inf')) else 25
        loop_max = self.hj_loop_max if self.hj_loop_max else float('inf')
        CLICK_WAIT  = 0.25         #点击后的基础防抖(事件驱动会覆盖长等待)
        self.message_output('绘卷启动：每轮探索%d次 ↔ 突破1次，循环上限%s' % (TANSUO_COUNT, ('%d' % loop_max) if loop_max != float('inf') else '不限'))
        next_mode = 'tansuo'       #首轮先探索；改成'tupo'则从突破开始
        cycle_done = 0             #已完成循环轮数

        def touch_pt(pt, w=20, h=20):
            xy = action.cheat(pt, w, h)   #范围内随机落点，非固定点
            action.touch(xy, self.thread_id)

        def appear(name, timeout=12):
            """事件驱动：等目标界面出现。返回True=出现,False=中断/超时"""
            want = self.imgs[name]
            deadline = time.time() + timeout
            while self.isRunning and time.time() < deadline:
                if len(action.locate(action.screenshot(self.thread_id), want, 0)) > 0:
                    return True
                if self.sleep_fast(0.15): return False
            self.message_output('等待界面[%s]出现超时' % name)
            return False

        def at_map(screen):
            """判据：绘卷主地图枢纽。用底部「妖气探索+结界突破」两个入口同时命中判定，
            比右侧章节面板(hj_map_panel会随滚动变化,匹配仅0.78)稳定得多。"""
            return (len(action.locate(screen, self.imgs['hj_tansuo_entry'], 0)) > 0 and
                    len(action.locate(screen, self.imgs['hj_tupo_entry'], 0)) > 0)

        def wait_map(max_sec):
            """事件驱动：等待绘卷地图出现。出现=True,中断/超时=False"""
            deadline = time.time() + max_sec
            while self.isRunning and time.time() < deadline:
                if at_map(action.screenshot(self.thread_id)):
                    return True
                if self.sleep_fast(0.2): return False
            return False

        def back_to_map(max_wait=25):
            """从任意子流程结束界面归位到绘卷主地图。返回True=成功,False=中断/失败。
            核心：每点一次返回就事件驱动等地图出现，绝不在过渡态重复点击，
            避免 tuichu2(左上角返回)被反复点导致一路退出到庭院。"""
            deadline = time.time() + max_wait
            while self.isRunning and time.time() < deadline:
                screen = action.screenshot(self.thread_id)
                #已到绘卷主地图(底部两个入口)
                if at_map(screen):
                    return True

                #胜利结算层(点击屏幕继续)：不点掉会挡住X/刷新的点击
                if 'dianjijixu' in self.imgs:
                    dp = action.locate(screen, self.imgs['dianjijixu'], 0)
                    if len(dp) > 0:
                        self.message_output('有结算界面未关闭，点击屏幕继续')
                        touch_pt(dp[0], 80, 20)
                        if self.sleep_fast(0.8): return False
                        continue

                #退出探索确认弹窗(确认退出探索吗？)：残留章节探索地图时的归位路径
                if 'tuichu_confirm' in self.imgs:
                    tc = action.locate(screen, self.imgs['tuichu_confirm'], 0)
                    if len(tc) > 0:
                        self.message_output('退出探索确认弹窗，点确认')
                        sx = screen.shape[1] / 1136
                        sy = screen.shape[0] / 640
                        touch_pt((int(665*sx), int(340*sy)), 30, 15)
                        if self.sleep_fast(1.5): return False
                        continue

                #章节详情界面(第二十八章"少女与面具"，右下组队/探索)：
                #实测探索结束/退出章节后游戏就停在这个界面
                if len(action.locate(screen, self.imgs['hj_chapter_tansuo'], 0)) > 0:
                    if next_mode == 'tansuo':
                        #主循环步骤2a支持「已在章节界面」直接点探索进入，直接当归位成功
                        self.message_output('在章节详情界面，直接进入探索流程')
                        return True
                    #需要大地图(进突破)：点左上返回箭头，实测正常回大地图
                    self.message_output('在章节详情界面，点返回箭头回大地图')
                    sx = screen.shape[1] / 1136
                    sy = screen.shape[0] / 640
                    touch_pt((int(30*sx), int(27*sy)), 8, 8)
                    if wait_map(6): return True
                    #若意外退到庭院，下一轮由庭院分支点探索灯笼自愈
                    continue

                #突破界面：点右上角X，然后等地图出现
                #注意：进攻弹窗打开时刷新按钮被遮挡(shuaxin匹配不到)，但右上角X仍可见；
                #此时先点左侧空白处关掉弹窗，下一轮循环再走正常X返回，避免卡「无已知返回路径」
                xv = action.locate(screen, self.imgs['hj_tupo_x'], 0)
                if len(action.locate(screen, self.imgs['shuaxin'], 0)) > 0:
                    self.message_output('在突破界面，点X返回绘卷地图')
                    if len(xv) > 0:
                        touch_pt(xv[0], 60, 55)
                    else:
                        sx = screen.shape[1] / 1136
                        sy = screen.shape[0] / 640
                        touch_pt((int(1060*sx), int(122*sy)), 10, 10)
                    #先等突破界面真正消失，杜绝过渡态二次点击(会误触地图上的收起章节按钮)
                    self._wait_tpl_gone('shuaxin', 8)
                    if wait_map(6): return True
                    continue
                if len(xv) > 0:
                    sx = screen.shape[1] / 1136
                    sy = screen.shape[0] / 640
                    self.message_output('突破界面被进攻弹窗遮挡，点「个人」字样关弹窗')
                    gp = action.locate(screen, self.imgs['gerentupo'], 0)
                    if len(gp) > 0:
                        touch_pt(gp[0], 25, 40)
                    else:
                        touch_pt((int(1090*sx), int(270*sy)), 20, 40)
                    if self.sleep_fast(1.2): return False
                    continue

                #庭院：点中间漂浮的「探索」纸灯笼回到探索大地图(绘卷地图)，
                #给「从章节详情误退到庭院」等意外状态一条自愈路径
                if 'tingyuantansuo' in self.imgs:
                    tp = action.locate(screen, self.imgs['tingyuantansuo'], 0)
                    if len(tp) > 0:
                        self.message_output('在庭院，点探索灯笼回绘卷地图')
                        touch_pt(tp[0], 30, 40)
                        if wait_map(8): return True
                        continue

                #庭院/其它已知外围界面：绘卷入口在庭院右侧「活动」里，
                #这里不盲目点tuichu(会继续往外退)，而是等待或提示人工归位
                self.message_output('归位：当前界面无已知返回路径，等待中(请在绘卷地图)')
                if self.sleep_fast(1.0): return False
            self.message_output('归位绘卷地图超时')
            return False

        MAX_RETRY = 3   #单步界面等待失败后的最大重试次数，防偶发加载慢导致整脚本中止
        rounds = 0
        while self.isRunning:
            rounds += 1
            #---- 0. 残留突破界面(中断/上次券未尽)→继续突破而不是退出去 ----
            #进攻弹窗遮挡刷新按钮时shuaxin匹配不到，但hj_tupo_x(右上角X)仍可见；
            #tupo内部会点弹窗上的进攻继续打，券归零自动点X回图
            rs = action.screenshot(self.thread_id)
            if rs is not None and hasattr(rs, 'shape') and (
                    len(action.locate(rs, self.imgs['hj_tupo_x'], 0)) > 0 or
                    len(action.locate(rs, self.imgs['shuaxin'], 0)) > 0):
                self.message_output('检测到仍在突破界面，继续进攻(券归零自动返回)')
                self.tupo_huijuan()
                if not self.isRunning: break
                rs2 = action.screenshot(self.thread_id)
                if rs2 is not None and hasattr(rs2, 'shape') and \
                        len(action.locate(rs2, self.imgs['shuaxin'], 0)) == 0:
                    continue    #突破界面已退出(回到地图)，正常走归位
                #仍在突破界面说明tupo兜底失败，本次放弃继续突破，交给归位点X重置
                self.message_output('继续突破未能推进，转归位退出重置')

            #---- 1. 归位到绘卷主地图 ----
            if not back_to_map():
                break

            if next_mode == 'tansuo':
                #---- 2a. 绘卷地图→点右侧面板「第二十八章」文字，进章节界面 ----
                #注意：必须点章节面板的第二十八章(底部「妖气探索」入口是妖气副本菜单，不是章节界面)
                chapter_ok = False
                for attempt in range(MAX_RETRY):
                    screen = action.screenshot(self.thread_id)
                    sx = screen.shape[1] / 1136
                    sy = screen.shape[0] / 640
                    #若已经在章节界面(上次进入成功)，直接用
                    if len(action.locate(screen, self.imgs['hj_chapter_tansuo'], 0)) > 0:
                        chapter_ok = True
                        break
                    self.message_output('进入探索：点第二十八章(第%d次)' % (attempt+1))
                    cp28 = action.locate(screen, self.imgs['hj_chapter28'], 0)
                    if len(cp28) > 0:
                        #文字模板34x113，点中心偏下，cheat随机偏移
                        touch_pt((cp28[0][0]+56, cp28[0][1]+17), 60, 20)
                    else:
                        #面板可能被收起(此前过度点击X导致)：先点右缘「展开章节」按钮恢复
                        tg = action.locate(screen, self.imgs['hj_panel_toggle'], 0)
                        if len(tg) > 0:
                            self.message_output('章节面板被收起，点展开按钮恢复')
                            touch_pt(tg[0], 20, 20)
                            if not appear('hj_chapter28', 6):
                                self.message_output('展开后面板仍未出现，重试')
                            continue    #重新截屏，下一轮尝试点第二十八章
                        #兜底：面板第二十八章文字基准位置
                        touch_pt((int(1000*sx), int(415*sy)), 60, 20)
                    if appear('hj_chapter_tansuo', 15):
                        chapter_ok = True
                        break
                    self.message_output('未等到章节界面，重新归位重试')
                    if not back_to_map(): break
                if not chapter_ok:
                    self.message_output('进入探索失败(%d次)，跳过本轮' % MAX_RETRY)
                    next_mode = 'tupo'
                    continue
                if self.sleep_fast(CLICK_WAIT): break

                #---- 2b. 章节界面→点右下「探索」菱形按钮，等界面消失 ----
                sc = action.screenshot(self.thread_id)
                cp = action.locate(sc, self.imgs['hj_chapter_tansuo'], 0)
                if len(cp) > 0:
                    self.message_output('章节界面：点探索开始')
                    w = self.imgs['hj_chapter_tansuo'][0].shape[1]
                    h = self.imgs['hj_chapter_tansuo'][0].shape[0]
                    touch_pt(cp[0], w, h)
                    #等章节界面消失，确认已进入探索地图
                    if not self._wait_tpl_gone('hj_chapter_tansuo', 12):
                        self.message_output('章节界面未消失，重新归位')
                        continue
                else:
                    self.message_output('未找到章节探索按钮，等待子流程自适应')

                #---- 2c. 探索单刷N次(显式传次数，不侵入全局) ----
                self.message_output('开始探索单刷%d次' % TANSUO_COUNT)
                self.gouliang3(count_limit=TANSUO_COUNT)
                if not self.isRunning: break
                next_mode = 'tupo'

            else:
                #---- 3a. 绘卷地图→点「结界突破」入口，等突破界面出现 ----
                tupo_ok = False
                for attempt in range(MAX_RETRY):
                    screen = action.screenshot(self.thread_id)
                    sx = screen.shape[1] / 1136
                    sy = screen.shape[0] / 640
                    self.message_output('进入结界突破：点突破入口(第%d次)' % (attempt+1))
                    ep = action.locate(screen, self.imgs['hj_tupo_entry'], 0)
                    if len(ep) > 0:
                        touch_pt(ep[0], 50, 40)
                    else:
                        touch_pt((int(340*sx), int(590*sy)), 30, 20)
                    if appear('shuaxin', 15):
                        tupo_ok = True
                        break
                    self.message_output('未等到突破界面，重新归位重试')
                    if not back_to_map(): break
                if not tupo_ok:
                    self.message_output('进入突破失败(%d次)，跳过本轮' % MAX_RETRY)
                    next_mode = 'tansuo'
                    continue
                if self.sleep_fast(CLICK_WAIT): break

                #---- 3b. 结界突破(显式绘卷模式，券尽/CD自动点X回地图) ----
                self.message_output('开始结界突破')
                self.tupo_huijuan()
                if not self.isRunning: break
                next_mode = 'tansuo'

                #---- 3c. 循环计次：探索N次+突破1次=1轮，达到上限即结束 ----
                cycle_done += 1
                loop_str = ('%d' % loop_max) if loop_max != float('inf') else '不限'
                self.message_output('完成第%d轮循环(探索%d次+突破1次)，上限%s' % (cycle_done, TANSUO_COUNT, loop_str))
                if cycle_done >= loop_max:
                    self.message_output('绘卷循环次数上限(%d轮)，功能结束' % loop_max)
                    break

        self.message_output('绘卷循环结束')

    def _wait_tpl_gone(self, name, timeout=10):
        """通用事件驱动等待：目标模板从当前画面消失。中断/超时返回False"""
        want = self.imgs[name]
        deadline = time.time() + timeout
        while self.isRunning and time.time() < deadline:
            if len(action.locate(action.screenshot(self.thread_id), want, 0)) == 0:
                return True
            if self.sleep_fast(0.15): return False
        return False
