#ifndef TEST_OSAL_H
#define TEST_OSAL_H
unsigned int osal_irq_lock(void);
void osal_irq_restore(unsigned int key);
int osal_in_interrupt(void);
long osal_get_current_tid(void);
void osal_kthread_lock(void);
void osal_kthread_unlock(void);
int osal_printk(const char *,...);
void osal_panic(const char *,const char *,int,const char *);
unsigned long osal_msleep(unsigned int);
#endif
