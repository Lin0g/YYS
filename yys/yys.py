import sys,random,time
import numpy as np
from PyQt6.QtCore import QObject,pyqtSignal
import action

class Worker(QObject):
    finished = pyqtSignal(int)
    progress = pyqtSignal(str,int)
    start_task = pyqtSignal(int, int)  # Signal to start task with parameters
    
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
        {'description':'14 契灵boss（单刷）','func_name':self.qilingdanren,'count_default':200}]
        #功能序号
        self.index=index
        self.cishu_max=cishu_max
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
                        t=random.randint(500,750)/100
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

            #如果队友推出则自己也退出
            want = self.imgs['tiaozhanhuise']
            size = want[0].shape
            h, w , ___ = size
            target = screen
            pts = action.locate(target,want,0)
            if not len(pts) == 0:
                self.message_output('队友已退出')
                want = self.imgs['likaiduiwu']
                size = want[0].shape
                h, w , ___ = size
                target = screen
                pts = action.locate(target,want,0)
                if not len(pts) == 0:
                    xy = action.cheat(pts[0], w, h-10 )
                    action.touch(xy,self.thread_id)
                    t = random.randint(15,30) / 100
                    if self.sleep_fast(t): return
                    
            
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
                        t = random.randint(15,30) / 100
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
    def gouliang3(self):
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
                        self.message_output('探索次数：'+str(cishu)+'/'+str(self.cishu_max))
                        boss_done=False
                        boss_done_time=None
                        baoxiang_seen=False
                        baoxiang_wait=None
                        baoxiang_first=None
                        right_count=0
                        walk_dir='right'
                    if refresh>6 or cishu>self.cishu_max:
                        self.message_output('进攻次数上限')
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
