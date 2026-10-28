#ifndef TEST_OSAL_H
#define TEST_OSAL_H
unsigned int osal_irq_lock(void);
void osal_irq_restore(unsigned int key);
int osal_in_interrupt(void);
long osal_get_current_tid(void);
#endif
