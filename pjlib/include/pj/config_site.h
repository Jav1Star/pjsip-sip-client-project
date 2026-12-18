/*
 * config_site.h - PJSIP 站点自定义配置
 * 本实验：纯语音通话，禁用视频相关功能
 */
#ifndef __PJ_CONFIG_SITE_H__
#define __PJ_CONFIG_SITE_H__

/* 强制 64 位 Windows（MinGW x86_64 下 configure 未正确识别，导致 pj_ssize_t 回退为 4 字节的 long，
 * 进而使 pj_fd_set_t 无法容纳 fd_set，触发静态断言失败。这里显式开启 PJ_WIN64。） */
#define PJ_WIN64                    1

/* 禁用视频（本实验仅做语音通话） */
#define PJMEDIA_HAS_VIDEO           0

/* 默认开启常用音频编解码器 */
#define PJMEDIA_HAS_SPEEX_CODEC     1

#endif  /* __PJ_CONFIG_SITE_H__ */
