# Role mysql

## Troubleshooting

Some os generate a temporary root password. If you use the mysql role with auto provision you will get an ansible error like:
```text
TASK [mceikens.baremetalspray.provision : Abort on error] **********************
fatal: [example]: FAILED! => {"changed": false, "msg": "mysql.yml: SQL failed: ERROR 1045 (28000): Access denied for user 'root'@'localhost' (using password: YES)"}
```

You can find your temp. password in mysql.log file with:
```bash
sudo grep 'temporary password' /var/log/mysqld.log
```